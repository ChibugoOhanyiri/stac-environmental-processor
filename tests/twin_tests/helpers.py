"""Shared test helpers. Every fixture here is SYNTHETIC (made up for tests), never real data."""
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import Affine

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

NAMES = {0: "no change", 1: "always water", 2: "new dark water", 3: "land got louder", 4: "can't tell",
         255: "not observed"}


def write_labels(path: Path, arr: np.ndarray, transform=(10.0, 0.0, 1000.0, 0.0, -10.0, 2000.0),
                 epsg=32631, nodata=255):
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                       dtype="uint8", crs=f"EPSG:{epsg}", transform=Affine(*transform), nodata=nodata) as f:
        f.write(arr.astype("uint8"), 1)


def make_catalog(root: Path, arr: np.ndarray, *, item_id="synthetic-item", counts=None, transform=None,
                 receipt=True, labels_href="./labels.tif", run_id="R1", ref=("2026-08-01", "2026-09-01"),
                 when="2026-06-30T05:29:17Z"):
    """A one-item STAC-like catalogue in `root` mirroring the V1 layout."""
    t = transform or [10.0, 0.0, 1000.0, 0.0, -10.0, 2000.0]
    item_dir = root / "catalog" / item_id
    write_labels(item_dir / "labels.tif", arr, tuple(t))
    if receipt:
        (root / "evidence/runs").mkdir(parents=True, exist_ok=True)
        (root / "evidence/runs/receipt.json").write_text(json.dumps({"run_id": run_id, "outputs": []}))
    if counts is None:
        counts = {n: int((arr == c).sum()) for c, n in NAMES.items()}
    item = {"type": "Feature", "id": item_id, "properties": {
        "datetime": when, "lekki:role": "synthetic", "lekki:run_id": run_id, "proj:code": "EPSG:32631",
        "proj:transform": t, "proj:shape": list(arr.shape), "lekki:label_pixel_counts": counts,
        "lekki:pixel_area_m2": 100.0, "lekki:reference_window": {"start": ref[0], "end": ref[1]},
        "lekki:input_image_ids": {"event": ["SYNTH"]}},
        "assets": {"labels": {"href": labels_href, "classification:classes": [{"value": v} for v in NAMES]},
                   "receipt": {"href": "../../evidence/runs/receipt.json"}}}
    (item_dir / f"{item_id}.json").write_text(json.dumps(item))
    (root / "catalog/collection.json").write_text(json.dumps(
        {"links": [{"rel": "item", "href": f"./{item_id}/{item_id}.json"}]}))
    return item_dir
