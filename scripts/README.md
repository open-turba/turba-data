# Dataset extraction and provenance

## Data

- `src/turba_data/datasets/agricultural_parcels_morocco_medium.parquet`: 2,970 successfully extracted fertilizer recommendations from Moroccan agricultural parcels.
- `src/turba_data/datasets/esa_worldcereal_morocco_cereals_medium.parquet`: ESA WorldCereal-based fertilizer recommendations.
- Both datasets are maintained separately. The package provides a unified dataset at load time, while the merge script optionally materializes it.

## Reproduction

Install `scripts/requirements.txt`, then run from the repository root:

```bash
pip install -r scripts/requirements.txt

python scripts/extract_parcel_locations.py --shapefile /path/to/lulc_fielddata.shp

python scripts/extract_worldcereal_locations.py

python scripts/extract_fertimap.py data/processed/source_A_morocco_parcels_fertimap_queries.csv --output results/parcels --max-sites 10

python scripts/extract_fertimap.py data/processed/source_C_worldcereal_fertimap_queries.csv --output results/esa --max-sites 10

python scripts/merge_datasets.py src/turba_data/datasets/esa_worldcereal_morocco_cereals_medium.parquet src/turba_data/datasets/agricultural_parcels_morocco_medium.parquet data/turba_morocco_all_crops_medium.csv
```

Remove `--max-sites 10` for full extraction. Use `--resume-db` with the corresponding source checkpoint to resume interrupted extraction. Respect provider terms and request limits.

## Sources and provenance

- **Agricultural parcels:** Derived from the Moroccan crop and irrigation ground-truth dataset published by [Ouassanouan et al. (2026)](https://doi.org/10.1038/s41597-026-06993-y) in *Scientific Data*. The [original dataset](https://doi.org/10.6084/m9.figshare.28486022.v2) contains approximately 10,000 field-surveyed agricultural parcels. Original crop labels are mapped to compatible Fertimap workflows; these mappings do not necessarily establish irrigation practices.
- **ESA WorldCereal:** Agricultural locations extracted from the [WorldCereal GeoParquet dataset](https://data.source.coop/streambatch/worldcereal/world_cereals_scaled_final_all.geoparquet). Winter Cereals locations are mapped to Wheat (Rainfed), Wheat (Irrigated), and Barley (Rainfed), while Maize locations are mapped to Maize (Grain) and Maize (Silage). These mappings represent candidate crop scenarios rather than field-verified crop identities.
- **Geographic boundaries:** Natural Earth administrative boundaries, covering Morocco, including Western Sahara.
- **Fertimap:** Fertilizer recommendations are retrieved using `turba-client`. These are recommendation-system outputs, not experimentally measured fertilizer responses. The 62 pending Apple requests require explicit crop-ID support in the client.

## Data quality

- Unmapped crop observations are excluded.
- Each distinct location–crop combination is processed separately.
- Original soil values and source provenance are preserved.
- Zero pH values should be treated as missing during preprocessing and modeling.
- Extraction failures and ambiguous crop mappings are documented in the extraction logs.

## References

- Ouassanouan et al. (2026). *Scientific Data*. [Publication](https://doi.org/10.1038/s41597-026-06993-y) · [Dataset](https://doi.org/10.6084/m9.figshare.28486022.v2).
- [ESA WorldCereal](https://esa-worldcereal.org/).
- [Natural Earth](https://www.naturalearthdata.com/).
- [Turba Technical Report](https://arxiv.org/abs/2610.05949).
- [Turba Client](https://github.com/open-turba/turba-client).