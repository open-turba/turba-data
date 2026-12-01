from pathlib import Path
import pandas as pd
import sqlite3, json, time, shutil
from datetime import datetime, timezone
from importlib.metadata import version
from turba_client import TurbaClient
from tqdm.auto import tqdm

import argparse
import inspect

def main():
    global OUTPUT, TARGET_LEVELS, MAX_SITES, SLEEP_SECONDS, MAX_CONSECUTIVE_ERRORS, RESUME_DB, inputs, site_groups, allowed_pairs, conn, client
    parser = argparse.ArgumentParser()
    parser.add_argument('locations', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resume-db', type=Path)
    parser.add_argument('--max-sites', type=int)
    args = parser.parse_args()
    OUTPUT = args.output
    OUTPUT.mkdir(parents=True, exist_ok=True)
    TARGET_LEVELS = ['medium']
    MAX_SITES = args.max_sites
    SLEEP_SECONDS = 1.0
    MAX_CONSECUTIVE_ERRORS = 5
    RESUME_DB = args.resume_db
    source_A = pd.read_parquet(args.locations) if args.locations.suffix == '.parquet' else pd.read_csv(args.locations)
    # Keep mapped Source A rows only; retain all distinct crop IDs at a site.
    inputs = source_A.assign(input_group='mapped').copy()
    for c in ['longitude','latitude','crop_id']:
        inputs[c] = pd.to_numeric(inputs[c], errors='coerce')
    valid = inputs.longitude.between(-180,180) & inputs.latitude.between(-90,90)
    mapped = inputs.crop_id.notna() & inputs.crop_id.gt(0) & inputs.crop_id.mod(1).eq(0)
    if 'fertimap_mapped' in inputs.columns:
        mapped &= inputs.fertimap_mapped.astype(str).str.lower().isin(['true','1','1.0'])
    inputs.loc[~mapped].to_csv(OUTPUT/'unmapped_locations.csv', index=False)
    inputs.loc[~valid].to_csv(OUTPUT/'invalid_locations.csv', index=False)
    inputs = inputs.loc[valid & mapped].copy()
    inputs['crop_id'] = inputs.crop_id.astype(int)
    inputs['site_key'] = inputs.apply(lambda r: f'{r.longitude:.6f},{r.latitude:.6f}', axis=1)
    inputs.to_parquet(OUTPUT/'location_provenance.parquet', index=False)
    print('Mapped rows:', len(inputs), '| Unique sites:', inputs.site_key.nunique(), '| Unique site/crop requests:', len(inputs.drop_duplicates(['site_key','crop_id'])))
    site_groups = list(inputs.groupby('site_key', sort=True))
    allowed_pairs = set(zip(inputs.site_key, inputs.crop_id))

    db_path = OUTPUT/'checkpoint.sqlite'
    if RESUME_DB is not None and not db_path.exists():
        shutil.copy2(RESUME_DB, db_path)
    conn = sqlite3.connect(db_path)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS catalog(site TEXT PRIMARY KEY, payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS results(site TEXT, crop INTEGER, level TEXT, payload TEXT NOT NULL,
        PRIMARY KEY(site,crop,level));
    CREATE TABLE IF NOT EXISTS logs(ts TEXT, site TEXT, crop INTEGER, level TEXT, status TEXT, detail TEXT);
    CREATE TABLE IF NOT EXISTS links(site TEXT, crop INTEGER, input_group TEXT, mapping TEXT,
        PRIMARY KEY(site,crop,input_group,mapping));
    """)
    client = TurbaClient(timeout=30, sleep_seconds=SLEEP_SECONDS, max_retries=2)

    def log(site,crop,level,status,detail=''):
        conn.execute('INSERT INTO logs VALUES (?,?,?,?,?,?)',
            (datetime.now(timezone.utc).isoformat(),site,crop,level,status,str(detail)))
        conn.commit()

    def restricted(exc):
        import re
        return bool(re.search(r'\b(401|403|429)\b|too many requests|forbidden|rate.limit',str(exc),re.I))

    def catalog_for(site,lon,lat):
        hit = conn.execute('SELECT payload FROM catalog WHERE site=?',(site,)).fetchone()
        if hit: return pd.DataFrame(json.loads(hit[0]))
        df = client.list_crops(longitude=lon, latitude=lat)
        if not isinstance(df,pd.DataFrame) or not {'crop_id','crop_name'}.issubset(df.columns):
            raise ValueError('Unexpected crop catalog schema')
        df = df.dropna(subset=['crop_id','crop_name']).copy()
        df['crop_id'] = pd.to_numeric(df.crop_id,errors='raise').astype(int)
        df = df.drop_duplicates(['crop_id','crop_name'])
        if df.empty: raise ValueError('Empty crop catalog')
        conn.execute('INSERT INTO catalog VALUES (?,?)',(site,df.to_json(orient='records')))
        conn.commit()
        return df

    def plan_site(rows, catalog):
        available = set(catalog.crop_id.astype(int))
        plan = set()
        mapped = set(rows.crop_id.astype(int))
        for crop in mapped - available:
            log(rows.site_key.iloc[0], int(crop), None, 'unavailable_mapped_crop', 'mapped')
        for crop in mapped & available:
            plan.add((int(crop), 'mapped', 'source_mapped'))
        return plan

    def export_results():
        results = []
        for site,crop,level,payload in conn.execute('SELECT * FROM results'):
            if (site,crop) not in allowed_pairs or level not in TARGET_LEVELS:
                continue
            for r in json.loads(payload):
                results.append(dict(r,site_key=site,requested_crop_id=crop,requested_target_level=level))
        df = pd.DataFrame(results)
        if not df.empty:
            df.to_csv(OUTPUT/'recommendations.csv',index=False)
            df.to_parquet(OUTPUT/'recommendations.parquet',index=False)
        for table in ['logs','links','catalog']:
            frame = pd.read_sql_query(f'SELECT * FROM {table}',conn)
            frame = frame[frame.site.isin(inputs.site_key)]
            if table == 'links':
                frame = frame[(frame.input_group.isin(['A', 'mapped'])) & (frame.mapping == 'source_mapped')]
                frame = frame.loc[[ (s,c) in allowed_pairs for s,c in zip(frame.site,frame.crop) ]] if len(frame) else frame
            frame.to_csv(OUTPUT/f'{table}.csv',index=False)
        print('Saved recommendation rows:',len(df))
        return df

    supports_id = "crop_id" in inspect.signature(client.get_recommendations).parameters
    errors = 0
    processed = 0
    stop = False
    try:
        for site, rows in tqdm(site_groups, desc='Sites'):
            lon,lat = map(float,site.split(','))
            try:
                catalog = catalog_for(site,lon,lat)
                plan = plan_site(rows,catalog)
                conn.executemany('INSERT OR IGNORE INTO links VALUES (?,?,?,?)',
                    [(site,crop,group,mapping) for crop,group,mapping in plan])
                conn.commit()
            except Exception as exc:
                log(site,None,None,'catalog_error',repr(exc))
                errors += 1
                if restricted(exc) or errors >= MAX_CONSECUTIVE_ERRORS: break
                continue
            pending = [(crop,level) for crop in sorted({p[0] for p in plan}) for level in TARGET_LEVELS
                       if not conn.execute('SELECT 1 FROM results WHERE site=? AND crop=? AND level=?',(site,crop,level)).fetchone()]
            if not pending: continue
            if MAX_SITES is not None and processed >= MAX_SITES: break
            processed += 1
            for crop,level in pending:
                names = catalog.loc[catalog.crop_id.eq(crop),'crop_name'].unique()
                if not supports_id and (len(names)!=1 or catalog.loc[catalog.crop_name.eq(names[0]),'crop_id'].nunique()!=1):
                    log(site,crop,level,'ambiguous_crop_name','Client name-based API cannot resolve this ID safely')
                    continue
                try:
                    df = client.get_recommendations(longitude=lon,latitude=lat,
                        target_yield_level=level, **({'crop_id': crop} if supports_id else {'crop_name': str(names[0])}))
                    if not isinstance(df,pd.DataFrame) or df.empty:
                        raise ValueError('Empty or unexpected recommendation response')
                    if 'crop_id' not in df.columns or not pd.to_numeric(df.crop_id,errors='coerce').eq(crop).all():
                        raise ValueError('Returned crop ID does not match requested crop')
                    required = ['N_kg_ha','P_kg_ha','K_kg_ha']
                    if not set(required).issubset(df.columns) or df[required].isna().any().any():
                        raise ValueError('Missing NPK recommendation fields')
                    df = df.assign(query_longitude=lon,query_latitude=lat,
                        extracted_at=datetime.now(timezone.utc).isoformat(),client_version=version('turba-client'))
                    conn.execute('INSERT OR REPLACE INTO results VALUES (?,?,?,?)',
                        (site,crop,level,df.to_json(orient='records',date_format='iso')))
                    log(site,crop,level,'success',f'{len(df)} rows')
                    errors = 0
                except Exception as exc:
                    log(site,crop,level,'recommendation_error',repr(exc))
                    errors += 1
                    if restricted(exc) or errors >= MAX_CONSECUTIVE_ERRORS:
                        stop = True
                        break
                finally:
                    time.sleep(SLEEP_SECONDS)
            if stop: break
    finally:
        recommendations = export_results()
        conn.commit()

    conn.close()

if __name__ == "__main__":
    main()
