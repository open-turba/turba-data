from __future__ import annotations

import json
from importlib.resources import as_file, files
from pathlib import Path

import pandas as pd


def _load_registry() -> dict:
    registry_path = files("turba_data").joinpath("registry.json")
    return json.loads(registry_path.read_text(encoding="utf-8"))


def list_datasets() -> list[str]:
    registry = _load_registry()
    return [dataset["id"] for dataset in registry["datasets"]]



def load_dataset(dataset: str):
    registry = _load_registry()

    for item in registry["datasets"]:
        if dataset == item["id"]:
            if item.get("format") == "combined":
                return pd.concat([load_dataset(name) for name in item["components"]], ignore_index=True, sort=False)
            resource = files("turba_data").joinpath(item["file"])
            with as_file(resource) as local_path:
                frame = pd.read_parquet(Path(local_path))
            if item.get("source"):
                frame["source"] = item["source"]
            return frame

    available = ", ".join(list_datasets())
    raise ValueError(f"Unknown dataset: {dataset}. Available datasets: {available}")
