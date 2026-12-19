"""Read the V1 STAC catalogue read-only and validate each Item's labels and receipt before any analysis.

Every failure raises TwinInputError with a message that names the file and the problem. Nothing here
writes to catalog/, outputs/ or evidence/.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import rasterio

# Class codes from src/water.py (kept as literals so a silent change there fails the tests).
NO_CHANGE, PERSISTENT_WATER, NEW_DARK_WATER, LAND_LOUDER, CANT_TELL, NOT_OBSERVED = 0, 1, 2, 3, 4, 255
CLASS_NAMES = {NO_CHANGE: "no change", PERSISTENT_WATER: "always water", NEW_DARK_WATER: "new dark water",
               LAND_LOUDER: "land got louder", CANT_TELL: "can't tell", NOT_OBSERVED: "not observed"}
# Public wording for the twin: radar brightening is a signal, not a flood.
PUBLIC_NAMES = {NO_CHANGE: "no change", PERSISTENT_WATER: "persistent water (JRC)",
                NEW_DARK_WATER: "new dark water", LAND_LOUDER: "radar brightening",
                CANT_TELL: "ambiguous change", NOT_OBSERVED: "unobserved"}


class TwinInputError(ValueError):
    """An input failed validation; analysis must not continue on it."""


@dataclass
class LabelItem:
    item_id: str
    item_path: Path
    datetime_utc: str
    role: str
    labels_path: Path
    receipt_path: Path
    receipt: dict
    epsg: int
    transform: tuple
    shape: tuple
    declared_counts: dict
    declared_classes: set
    pixel_area_m2: float
    reference_window: dict
    input_image_ids: dict
    run_id: str
    properties: dict = field(repr=False, default_factory=dict)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


TEXT_SUFFIXES = {".csv", ".md", ".json", ".js", ".html", ".txt", ".geojson", ".css", ".svg"}


def content_hash(path: Path) -> str:
    """SHA-256 that ignores CRLF vs LF for text files, so a Windows-made file and its git checkout match."""
    data = Path(path).read_bytes()
    if Path(path).suffix.lower() in TEXT_SUFFIXES:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _inside(root: Path, base: Path, href: str) -> Path:
    """Resolve a relative href without following symlinks out of the checkout; reject traversal/URLs."""
    if "://" in href or href.startswith("/") or (len(href) > 1 and href[1] == ":"):
        raise TwinInputError(f"absolute or external asset link not allowed: {href}")
    joined = Path(os.path.normpath(base / href))
    if os.path.commonpath([joined, root]) != str(root):
        raise TwinInputError(f"asset link escapes the project folder: {href}")
    return joined


def load_items(root: Path, collection_rel: str = "catalog/collection.json") -> list[LabelItem]:
    root = Path(os.path.normpath(Path(root).absolute()))
    col_path = root / collection_rel
    if not col_path.is_file():
        raise TwinInputError(f"collection not found: {col_path}")
    collection = json.loads(col_path.read_text(encoding="utf-8"))
    links = [x for x in collection.get("links", []) if x.get("rel") == "item"]
    if not links:
        raise TwinInputError(f"collection has no item links: {col_path}")
    return [read_item(root, _inside(root, col_path.parent, x["href"])) for x in links]


def read_item(root: Path, item_path: Path) -> LabelItem:
    if not item_path.is_file():
        raise TwinInputError(f"item file missing: {item_path}")
    data = json.loads(item_path.read_text(encoding="utf-8"))
    props, assets = data.get("properties", {}), data.get("assets", {})
    for key in ("labels", "receipt"):
        if key not in assets:
            raise TwinInputError(f"{data.get('id')}: asset '{key}' missing")
    labels = _inside(root, item_path.parent, assets["labels"]["href"])
    receipt = _inside(root, item_path.parent, assets["receipt"]["href"])
    if not labels.is_file():
        raise TwinInputError(f"{data['id']}: labels file missing: {labels}")
    if not receipt.is_file():
        raise TwinInputError(f"{data['id']}: receipt missing: {receipt}")
    receipt_data = json.loads(receipt.read_text(encoding="utf-8"))
    if receipt_data.get("run_id") != props.get("lekki:run_id"):
        raise TwinInputError(f"{data['id']}: receipt run_id {receipt_data.get('run_id')} "
                             f"does not match item {props.get('lekki:run_id')}")
    code = props.get("proj:code", "")
    if not code.startswith("EPSG:"):
        raise TwinInputError(f"{data['id']}: proj:code missing")
    classes = {c["value"] for c in assets["labels"].get("classification:classes", [])}
    return LabelItem(
        item_id=data["id"], item_path=item_path, datetime_utc=props["datetime"], role=props.get("lekki:role", ""),
        labels_path=labels, receipt_path=receipt, receipt=receipt_data, epsg=int(code.split(":")[1]),
        transform=tuple(props["proj:transform"][:6]), shape=tuple(props["proj:shape"]),
        declared_counts=props.get("lekki:label_pixel_counts", {}), declared_classes=classes,
        pixel_area_m2=float(props["lekki:pixel_area_m2"]), reference_window=props.get("lekki:reference_window", {}),
        input_image_ids=props.get("lekki:input_image_ids", {}), run_id=props["lekki:run_id"], properties=props)


def read_labels(item: LabelItem, expected_sha256: str | None = None) -> np.ndarray:
    """Open the labels GeoTIFF and prove it matches its Item before returning the array."""
    if expected_sha256 is not None:
        got = sha256(item.labels_path)
        if got != expected_sha256:
            raise TwinInputError(f"{item.item_id}: labels checksum {got[:12]}... != expected {expected_sha256[:12]}...")
    with rasterio.open(item.labels_path) as src:
        if src.count != 1 or src.dtypes[0] != "uint8":
            raise TwinInputError(f"{item.item_id}: labels must be one uint8 band")
        if src.nodata != NOT_OBSERVED:
            raise TwinInputError(f"{item.item_id}: labels nodata is {src.nodata}, expected {NOT_OBSERVED}")
        if src.crs is None or src.crs.to_epsg() != item.epsg:
            raise TwinInputError(f"{item.item_id}: raster CRS {src.crs} != item EPSG:{item.epsg}")
        if not np.allclose(tuple(src.transform)[:6], item.transform):
            raise TwinInputError(f"{item.item_id}: raster grid {tuple(src.transform)[:6]} shifted from item {item.transform}")
        if src.shape != item.shape:
            raise TwinInputError(f"{item.item_id}: raster shape {src.shape} != item {item.shape}")
        arr = src.read(1)
    found = set(np.unique(arr).tolist())
    unknown = found - set(CLASS_NAMES) | (found - item.declared_classes if item.declared_classes else set())
    if unknown:
        raise TwinInputError(f"{item.item_id}: unknown label codes {sorted(unknown)}")
    return arr


def class_counts(arr: np.ndarray, mask: np.ndarray | None = None) -> dict:
    sel = arr if mask is None else arr[mask]
    return {name: int((sel == code).sum()) for code, name in CLASS_NAMES.items()}


def reconcile(item: LabelItem, arr: np.ndarray) -> dict:
    """Counts from the raster must equal the Item's declared counts and sum to the raster size."""
    counts = class_counts(arr)
    if sum(counts.values()) != arr.size:
        raise TwinInputError(f"{item.item_id}: class counts do not sum to raster size")
    if item.declared_counts and counts != item.declared_counts:
        diff = {k: (item.declared_counts.get(k), v) for k, v in counts.items() if item.declared_counts.get(k) != v}
        raise TwinInputError(f"{item.item_id}: raster counts differ from item properties {diff}")
    return counts


def read_occurrence(path: Path, item: LabelItem, expected_sha256: str | None) -> np.ndarray:
    """JRC water occurrence (0-100 %) on the same grid. Needed for the land denominator."""
    if not path.is_file():
        raise TwinInputError(f"JRC occurrence missing: {path}")
    if expected_sha256 and sha256(path) != expected_sha256:
        raise TwinInputError(f"JRC occurrence checksum differs from receipt: {path}")
    with rasterio.open(path) as src:
        if src.crs.to_epsg() != item.epsg or not np.allclose(tuple(src.transform)[:6], item.transform) \
                or src.shape != item.shape:
            raise TwinInputError("JRC occurrence grid does not match the labels grid")
        occ = src.read(1).astype("float64")
        nd = src.nodata
    if nd is not None and (occ == nd).any():
        raise TwinInputError("JRC occurrence has nodata cells; land denominator would be wrong")
    return occ
