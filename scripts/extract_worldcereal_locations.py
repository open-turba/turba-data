from location_utils import *


def main():
    aoi_gdf = load_morocco_western_sahara_aoi()
    worldcereal_local_candidates = [
        PROJECT_ROOT / "world_cereals_scaled_final_all.geoparquet",
        Path("/mnt/data/world_cereals_scaled_final_all.geoparquet"),
        AUX_DIR / "world_cereals_scaled_final_all.geoparquet",
    ]

    worldcereal_local_path = next(
        (p for p in worldcereal_local_candidates if p.exists()),
        AUX_DIR / "world_cereals_scaled_final_all.geoparquet",
    )

    if not worldcereal_local_path.exists():
        download_file(WORLDCEREAL_URL, worldcereal_local_path, timeout=300)

    _ = pq.read_schema(worldcereal_local_path)

    worldcereal_gdf = gpd.read_parquet(worldcereal_local_path)
    worldcereal_gdf = ensure_wgs84(worldcereal_gdf)

    worldcereal_points = pointify_geometries(worldcereal_gdf)

    worldcereal_raw = pd.DataFrame({
        "source_record_id": worldcereal_gdf.index.astype(str),
        "worldcereal_crop": worldcereal_gdf["Crop"] if "Crop" in worldcereal_gdf.columns else pd.NA,
        "worldcereal_country": worldcereal_gdf["Country (Admin 0)"] if "Country (Admin 0)" in worldcereal_gdf.columns else pd.NA,
        "worldcereal_state": worldcereal_gdf["State (Admin 1)"] if "State (Admin 1)" in worldcereal_gdf.columns else pd.NA,
        "aez_id": worldcereal_gdf["aez_id"] if "aez_id" in worldcereal_gdf.columns else pd.NA,
        "longitude": worldcereal_points.x,
        "latitude": worldcereal_points.y,
    })

    worldcereal_raw = spatial_filter_to_aoi_from_points(worldcereal_raw, aoi_gdf)

    # ----------------------------
    # Candidate mapping to fertimap
    # ----------------------------
    fertimap_CROP_ID = {
        1: "Wheat (Rainfed)",
        2: "Wheat (Irrigated)",
        3: "Barley (Rainfed)",
        6: "Maize (Grain)",
        7: "Maize (Silage)",
    }

    def normalize_worldcereal_crop(x):
        if pd.isna(x):
            return None
        return str(x).strip().lower()

    def map_worldcereal_crop_to_fertimap_ids(x):
        x = normalize_worldcereal_crop(x)
        if x == "maize":
            return [6, 7]
        if x == "winter cereals":
            return [1, 2, 3]
        return []

    def map_worldcereal_crop_to_note(x):
        x = normalize_worldcereal_crop(x)
        if x == "maize":
            return "Broad WorldCereal label mapped to both plausible fertimap maize crop identifiers."
        if x == "winter cereals":
            return "Broad WorldCereal label mapped to plausible fertimap winter cereal crop identifiers."
        return pd.NA

    # Location-level interim view before expansion
    source_C_locations = worldcereal_raw.copy()
    source_C_locations["fertimap_candidate_crop_ids"] = source_C_locations["worldcereal_crop"].apply(map_worldcereal_crop_to_fertimap_ids)
    source_C_locations["crop_id_note"] = source_C_locations["worldcereal_crop"].apply(map_worldcereal_crop_to_note)

    # Final Source C query dataset: one row per candidate fertimap crop
    source_C_expanded = source_C_locations.copy()
    source_C_expanded = source_C_expanded[
        source_C_expanded["fertimap_candidate_crop_ids"].map(len) > 0
    ].copy()

    source_C_expanded = source_C_expanded.explode("fertimap_candidate_crop_ids", ignore_index=True)
    source_C_expanded["crop_id"] = pd.to_numeric(
        source_C_expanded["fertimap_candidate_crop_ids"], errors="coerce"
    )
    source_C_expanded = source_C_expanded[source_C_expanded["crop_id"].notna()].copy()
    source_C_expanded["crop_id"] = source_C_expanded["crop_id"].astype(int)
    source_C_expanded["crop_name"] = source_C_expanded["crop_id"].map(fertimap_CROP_ID)
    source_C_expanded["fertimap_mapped"] = True

    source_C_expanded = source_C_expanded.drop(columns=["fertimap_candidate_crop_ids"], errors="ignore")

    source_C = standardize_source_schema(source_C_expanded, "esa_worldcereal")
    source_C = add_coordinate_keys(source_C)
    source_C = source_C.drop_duplicates(
        subset=["source", "source_record_id", "crop_id", "coord_key"]
    ).reset_index(drop=True)

    save_csv_and_parquet(source_C, INTERIM_DIR / "source_C_worldcereal_locations")
    save_csv_and_parquet(
        source_C[
            [
                "source",
                "source_record_id",
                "longitude",
                "latitude",
                "crop_id",
                "crop_name",
                "coord_key",
                "aoi_name",
                "worldcereal_crop",
                "worldcereal_country",
                "worldcereal_state",
                "aez_id",
            ]
        ],
        PROCESSED_DIR / "source_C_worldcereal_fertimap_queries"
    )


if __name__ == "__main__":
    main()
