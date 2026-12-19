"""Sensitivity from SOURCE arrays (never from the classified image): the V1 nine rule settings and a
one-cell positional shift. Ranges are sensitivity, not confidence intervals."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
import shapely
from shapely import affinity

import water  # src/water.py (V1 rules)

SMOOTH_PX = (3, 5, 7)
CHANGE_DB = (3.0, 3.5, 4.0)
SHIFTS = {"north": (0, 10), "south": (0, -10), "east": (10, 0), "west": (-10, 0)}


def read_pair(aligned: Path, case: str):
    with rasterio.open(aligned / f"{case}_event.tif") as e, rasterio.open(aligned / f"{case}_reference.tif") as r:
        return e.read(1), r.read(1)


def relabel(event, reference, occ, rules: dict, nodata: float, smooth_px: int, change_db: float) -> np.ndarray:
    return water.classify(water.smooth_db(event, smooth_px, nodata), water.smooth_db(reference, smooth_px, nodata),
                          occ, nodata, change_db, rules["water_db"], rules["persistent_pct"])


def overlap_counts(signal, tree: shapely.STRtree, geoms: np.ndarray, window) -> tuple[int, float]:
    """Buildings (already merged by ID, clipped to window) with overlap area > 0, and total overlap m2.
    Pairs each building only with nearby parts of the signal (signals can have thousands of parts)."""
    if signal.is_empty:
        return 0, 0.0
    parts = shapely.get_parts(signal)
    pi, bi = tree.query(parts, predicate="intersects")
    if bi.size == 0:
        return 0, 0.0
    areas = np.zeros(len(geoms))
    np.add.at(areas, bi, shapely.area(shapely.intersection(parts[pi], geoms[bi])))
    return int((areas > 0).sum()), float(areas.sum())


def shifted(signal, direction: str):
    dx, dy = SHIFTS[direction]
    return affinity.translate(signal, dx, dy)
