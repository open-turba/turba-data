# Imports and notebook display settings

from __future__ import annotations

import re
import unicodedata
import warnings
import zipfile
from pathlib import Path

import fiona
import geopandas as gpd
import pandas as pd
import pyarrow.parquet as pq
import requests

# Configuration

PROJECT_ROOT = Path.cwd()

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
TABLES_DIR = PROJECT_ROOT / "tables"
AUX_DIR = DATA_DIR / "auxiliary"

for path in [RAW_DIR, INTERIM_DIR, PROCESSED_DIR, TABLES_DIR, AUX_DIR]:
    path.mkdir(parents=True, exist_ok=True)

# Study area:  Morocco
AOI_ADMIN0_NAMES = ["Morocco", "Western Sahara"]

# External sources
NATURAL_EARTH_URL = "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries.zip"
WORLDCEREAL_URL = "https://data.source.coop/streambatch/worldcereal/world_cereals_scaled_final_all.geoparquet"

# Local parcel source candidates
PARCEL_SHAPEFILE_CANDIDATES = [
    Path("/kaggle/input/datasets/abdelghanibelgaid/crop-and-irrigation-type-for-morocco/lulc_fielddata.shp"),
    Path("/mnt/data/lulc_fielddata.shp"),
    PROJECT_ROOT / "lulc_fielddata.shp",
]

# Selected fertimap crop mapping used only for the Moroccan parcel source
fertimap_SELECTED_CROP_ID = {
    13: "Olive (Rainfed)",
    14: "Olive (Irrigated)",
    15: "Apple Tree",
    16: "Apple Tree",
    17: "Peach",
    19: "Plum",
    20: "Citrus (Oranges)",
    21: "Citrus (Small Fruits)",
    32: "Table Grapevine",
    34: "Almond",
}

SOURCE_PRIORITY = {
    "morocco_agricultural_parcels_gt": 1,
    "openstreetmap_geofabrik_morocco": 2,
    "esa_worldcereal": 3,
}

def find_existing_path(candidates: list[Path]) -> Path:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"None of the expected paths exist: {candidates}")

def download_file(url: str, destination: Path, timeout: int = 300, chunk_size: int = 1024 * 1024) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return destination

    response = requests.get(url, stream=True, timeout=timeout)
    response.raise_for_status()

    with open(destination, "wb") as f:
        for chunk in response.iter_content(chunk_size=chunk_size):
            if chunk:
                f.write(chunk)

    return destination

def extract_zip(zip_path: Path, extract_dir: Path) -> Path:
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)
    return extract_dir

def ensure_wgs84(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    if gdf.crs is None:
        gdf = gdf.set_crs(4326)
    elif gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(4326)
    return gdf

def normalize_text(value) -> str | None:
    if pd.isna(value):
        return None
    value = str(value).strip().lower()
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-z0-9]+", " ", value).strip()
    return value

def load_morocco_western_sahara_aoi() -> gpd.GeoDataFrame:
    zip_path = AUX_DIR / "ne_10m_admin_0_countries.zip"
    extract_dir = AUX_DIR / "ne_10m_admin_0_countries"

    if not zip_path.exists():
        download_file(NATURAL_EARTH_URL, zip_path)

    if not extract_dir.exists():
        extract_zip(zip_path, extract_dir)

    shp_candidates = list(extract_dir.rglob("*.shp"))
    if not shp_candidates:
        raise FileNotFoundError("Natural Earth shapefile was not found after extraction.")

    world = gpd.read_file(shp_candidates[0])
    world = ensure_wgs84(world)

    possible_name_cols = ["ADMIN", "NAME", "NAME_LONG", "NAME_EN", "SOVEREIGNT", "BRK_NAME"]
    name_col = next((c for c in possible_name_cols if c in world.columns), None)
    if name_col is None:
        raise KeyError(f"Could not identify an admin-0 name column. Available columns: {list(world.columns)}")

    aoi = world[world[name_col].isin(AOI_ADMIN0_NAMES)].copy()
    if aoi.empty:
        raise ValueError(f"AOI could not be built from names {AOI_ADMIN0_NAMES} using column '{name_col}'.")

    aoi["aoi_name"] = aoi[name_col]
    return aoi[["aoi_name", "geometry"]].reset_index(drop=True)

def pointify_geometries(gdf: gpd.GeoDataFrame) -> gpd.GeoSeries:
    gdf = ensure_wgs84(gdf)
    geom_type = gdf.geometry.geom_type.astype(str).str.lower()
    points = gdf.geometry.copy()
    non_points = geom_type != "point"
    if non_points.any():
        points.loc[non_points] = gdf.loc[non_points].representative_point()
    return points

def spatial_filter_to_aoi_from_points(
    df: pd.DataFrame,
    aoi_gdf: gpd.GeoDataFrame,
    lon_col: str = "longitude",
    lat_col: str = "latitude",
) -> pd.DataFrame:
    point_gdf = gpd.GeoDataFrame(
        df.copy(),
        geometry=gpd.points_from_xy(df[lon_col], df[lat_col]),
        crs="EPSG:4326",
    )
    joined = gpd.sjoin(point_gdf, aoi_gdf[["aoi_name", "geometry"]], how="inner", predicate="intersects")
    joined = joined.drop(columns=["index_right", "geometry"])
    return pd.DataFrame(joined)

def map_tree_to_fertimap_ids(tree_value) -> list[int]:
    tree_n = normalize_text(tree_value)

    if tree_n is None:
        return []

    if tree_n in {"olive", "olives"}:
        return [13, 14]
    if tree_n in {"apple", "apples"}:
        return [15, 16]
    if tree_n in {"peach", "peaches"}:
        return [17]
    if tree_n in {"plum", "plums"}:
        return [19]
    if tree_n in {"citrus fruits", "citrus fruit", "citrus"}:
        return [20, 21]
    if tree_n in {"grapes", "grape"}:
        return [32]
    if tree_n in {"almond", "almonds"}:
        return [34]

    return []

def add_coordinate_keys(
    df: pd.DataFrame,
    lon_col: str = "longitude",
    lat_col: str = "latitude",
    decimals: int = 6,
) -> pd.DataFrame:
    out = df.copy()
    out["longitude_round"] = out[lon_col].round(decimals)
    out["latitude_round"] = out[lat_col].round(decimals)
    out["coord_key"] = out["longitude_round"].astype(str) + "," + out["latitude_round"].astype(str)
    return out

def standardize_source_schema(df: pd.DataFrame, source_name: str) -> pd.DataFrame:
    output = df.copy()
    output["source"] = source_name

    required_cols = [
        "source",
        "source_record_id",
        "longitude",
        "latitude",
        "crop_id",
        "crop_name",
        "fertimap_mapped",
        "crop_id_note",
        "raw_crop",
        "raw_tree",
        "raw_irrigation",
        "date",
        "season",
        "osm_feature_type",
        "osm_name",
        "osm_layer",
        "worldcereal_crop",
        "worldcereal_country",
        "worldcereal_state",
        "aez_id",
        "aoi_name",
    ]

    for col in required_cols:
        if col not in output.columns:
            output[col] = pd.NA

    output = output[required_cols]
    return output

def save_csv_and_parquet(df: pd.DataFrame, stem: Path) -> None:
    stem.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(stem.with_suffix(".csv"), index=False, encoding="utf-8")
    df.to_parquet(stem.with_suffix(".parquet"), index=False)
