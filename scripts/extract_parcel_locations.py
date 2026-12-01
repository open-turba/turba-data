from location_utils import *

import argparse

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--shapefile", type=Path)
    args = parser.parse_args()
    aoi_gdf = load_morocco_western_sahara_aoi()
    parcel_shp_path = find_existing_path([args.shapefile] if args.shapefile else PARCEL_SHAPEFILE_CANDIDATES)

    parcel_gdf = gpd.read_file(parcel_shp_path)
    parcel_gdf = parcel_gdf[parcel_gdf.geometry.notna() & ~parcel_gdf.geometry.is_empty].copy()
    parcel_gdf = ensure_wgs84(parcel_gdf)

    parcel_points = pointify_geometries(parcel_gdf)

    parcels_raw = pd.DataFrame({
        "source_record_id": parcel_gdf["parcel_id"].astype(str) if "parcel_id" in parcel_gdf.columns else pd.RangeIndex(len(parcel_gdf)).astype(str),
        "date": parcel_gdf["date"] if "date" in parcel_gdf.columns else pd.NA,
        "raw_crop": parcel_gdf["crop"] if "crop" in parcel_gdf.columns else pd.NA,
        "season": parcel_gdf["season"] if "season" in parcel_gdf.columns else pd.NA,
        "raw_tree": parcel_gdf["tree"] if "tree" in parcel_gdf.columns else pd.NA,
        "raw_irrigation": parcel_gdf["irrigation"] if "irrigation" in parcel_gdf.columns else pd.NA,
        "longitude": parcel_points.x,
        "latitude": parcel_points.y,
    })

    parcels_raw = spatial_filter_to_aoi_from_points(parcels_raw, aoi_gdf)

    parcels_raw["crop_id_list"] = parcels_raw["raw_tree"].apply(map_tree_to_fertimap_ids)
    parcels_mapped = parcels_raw[parcels_raw["crop_id_list"].map(len) > 0].copy()
    parcels_mapped = parcels_mapped.explode("crop_id_list").rename(columns={"crop_id_list": "crop_id"}).reset_index(drop=True)

    parcels_mapped["crop_id"] = pd.to_numeric(parcels_mapped["crop_id"], errors="coerce").astype("Int64")
    parcels_mapped["crop_name"] = parcels_mapped["crop_id"].map(fertimap_SELECTED_CROP_ID)
    parcels_mapped["fertimap_mapped"] = True
    parcels_mapped["crop_id_note"] = "Mapped from Source A orchard/tree classes to selected fertimap crop identifiers."

    source_A = standardize_source_schema(parcels_mapped, "morocco_agricultural_parcels_gt")
    source_A = add_coordinate_keys(source_A)
    source_A = source_A.drop_duplicates(subset=["source", "source_record_id", "crop_id", "coord_key"]).reset_index(drop=True)

    save_csv_and_parquet(source_A, INTERIM_DIR / "source_A_morocco_parcels_locations")
    save_csv_and_parquet(
        source_A[["source", "source_record_id", "longitude", "latitude", "crop_id", "crop_name", "coord_key", "aoi_name"]],
        PROCESSED_DIR / "source_A_morocco_parcels_fertimap_queries"
    )


if __name__ == "__main__":
    main()
