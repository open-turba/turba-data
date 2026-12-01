<h1 align="center">turba-data</h1>

<p align="center">
  <strong>Dataset package for site-specific NPK fertilizer recommendations in Morocco.</strong>
</p>

<p align="center">
  <a href="https://pypi.org/project/turba-data/"><img src="https://img.shields.io/pypi/v/turba-data.svg?label=PyPI" alt="PyPI" /></a>
  <a href="https://badge.socket.dev/pypi/package/turba-data?artifact_id=tar-gz"><img src="https://badge.socket.dev/pypi/package/turba-data?artifact_id=tar-gz" alt="Socket Security" /></a>
  <a href="https://pepy.tech/project/turba-data"><img src="https://static.pepy.tech/badge/turba-data" alt="Downloads" /></a>
  <a href="https://arxiv.org/abs/2610.05949"><img src="https://img.shields.io/badge/arXiv-2610.05949-b31b1b.svg" alt="arXiv" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT" /></a>
</p>

`turba-data` is the data package of the Turba ecosystem. It provides datasets for site-specific fertilizer recommendation through a simple Python API, alongside reproducible data extraction and preparation scripts.

Future releases will expand coverage across crops, data sources, and geographic regions, and introduce hosted remote downloads as the collection grows.

## Install

```bash
pip install turba-data
````

This also installs:

- `pandas`
- `pyarrow`

## **Quick start**

```
import turba_data as td

# List available datasets
print(td.list_datasets())

# Load a specific dataset
df = td.load_dataset("esa_worldcereal_morocco_cereals_medium")
print(df.head())

# Load the combined dataset
df = td.load_dataset("turba_morocco_all_crops_medium")
print(df.head())
```

Datasets can also be exported to CSV:

```
df.to_csv("turba_morocco_all_crops_medium.csv", index=False)
```

## **Datasets**

| Dataset ID                               | Rows    | Source                                                                                         |
| ---------------------------------------- | ------- | ---------------------------------------------------------------------------------------------- |
| `esa_worldcereal_morocco_cereals_medium` | 132,017 | [ESA WorldCereal](https://esa-worldcereal.org/)                         |
| `agricultural_parcels_morocco_medium`    | 2,970   | [Ouassanouan et al. (2026)](https://doi.org/10.1038/s41597-026-06993-y) |
| `turba_morocco_all_crops_medium`         | 134,987 | Both sources                                                                                   |

The individual datasets are maintained separately, while the combined dataset is generated at load time. Source provenance is preserved through the `source` column, and source-specific fields are retained.

Cross-source duplicates are preserved. Missing values remain missing, and zero pH values should be treated as missing during preprocessing and modeling.

## **Data sources**

- **ESA WorldCereal:** Agricultural locations derived from the [WorldCereal GeoParquet dataset](https://data.source.coop/streambatch/worldcereal/world_cereals_scaled_final_all.geoparquet), covering cereal cultivation across Morocco.
- **Agricultural parcels:** Field-surveyed agricultural locations derived from the crop and irrigation ground-truth dataset published by [Ouassanouan et al. (2026)](https://doi.org/10.1038/s41597-026-06993-y) in *Scientific Data*. The original dataset is available on [Figshare](https://doi.org/10.6084/m9.figshare.28486022.v2).
- **Fertimap:** Site-specific NPK fertilizer recommendations and associated soil information extracted using [turba-client](https://github.com/open-turba/turba-client).

Source crop labels are mapped to compatible Fertimap workflows. These mappings may represent candidate crop and irrigation scenarios rather than field-verified conditions.

## **Reproduction**

Standalone Python scripts are provided for agricultural location extraction, crop mapping, fertilizer recommendation extraction, and dataset integration.

See [scripts/README.md](scripts/README.md) for data source URLs, extraction procedures, crop mappings, reproduction commands, and known limitations.

## **Repository structure**

- `src/turba_data/`: Dataset registry, loading API, and packaged Parquet files.
- `scripts/`: Data extraction, preparation, and integration scripts.
- `tests/`: Dataset and API tests.

## **Limitations**

- Fertimap outputs represent fertilizer recommendations rather than experimentally measured fertilizer responses.
- Dataset coverage and quality depend on the underlying agricultural location sources and recommendation system.
- Source-specific crop mappings, missing soil measurements, and geographic coverage should be considered when developing and evaluating models.

## **Related projects**

- [turba-client](https://github.com/open-turba/turba-client): Python client for agricultural data extraction.
- [turba-models](https://github.com/open-turba/turba-models): Machine learning models for site-specific fertilizer recommendation.

## **Citation**

If you use this package or its datasets in research, please cite the [Turba technical report](https://arxiv.org/abs/2610.05949) and the corresponding original data sources.

## **License**

The package source code is released under the MIT License. Upstream data remain subject to their respective licensing terms.