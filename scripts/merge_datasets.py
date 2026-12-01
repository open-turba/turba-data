"""Materialize a combined dataset with provenance and no cross-source deduplication."""
import argparse
from pathlib import Path
import pandas as pd

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('esa', type=Path)
    parser.add_argument('parcels', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    frames = []
    for path, source in [(args.esa, 'esa_worldcereal'), (args.parcels, 'morocco_agricultural_parcels_gt')]:
        df = pd.read_parquet(path) if path.suffix == '.parquet' else pd.read_csv(path)
        df['source'] = source
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True, sort=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.suffix == '.parquet':
        combined.to_parquet(args.output, index=False)
    else:
        combined.to_csv(args.output, index=False)
    print(combined.groupby('source').size())

if __name__ == '__main__':
    main()
