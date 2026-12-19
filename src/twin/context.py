"""B2 context layers: population (count grid), terrain (DSM) and slope, summarised against a selected signal.

Population: sum over original WorldPop cells of count x (cell area inside the polygon / cell area).
  Assumes people are spread evenly inside each ~100 m cell. Result = "modelled residents in cells overlapping
  the signal", never "people affected".
Terrain: Copernicus GLO-30 is a surface model (roofs, trees). Elevation bins use observed land as the
  denominator per bin; low-coverage bins are flagged. Association only, no causal claim.
"""
from __future__ import annotations

import numpy as np
import rasterio
import shapely
from rasterio.transform import Affine, from_origin
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window, from_bounds
from shapely.geometry import box

from twin.exposure import to_projected


def population_overlap(pop_path, polygons: dict, window_poly, epsg: int) -> dict:
    """polygons: name -> shapely polygon in EPSG:epsg. Returns sums per name plus coverage notes."""
    minx, miny, maxx, maxy = window_poly.bounds
    w, s, e, n = transform_bounds(f"EPSG:{epsg}", "EPSG:4326", minx, miny, maxx, maxy, densify_pts=21)
    pad = 0.002
    with rasterio.open(pop_path) as src:
        if src.crs.to_epsg() != 4326:
            raise ValueError("WorldPop grid expected in EPSG:4326")
        win = from_bounds(w - pad, s - pad, e + pad, n + pad, src.transform).round_offsets().round_lengths()
        win = win.intersection(Window(0, 0, src.width, src.height))  # never read past the file edge
        arr = src.read(1, window=win, masked=True)
        t = src.window_transform(win)
        meta = {"pixel_deg": src.transform.a, "nodata": src.nodata}
    rows, cols = np.indices(arr.shape)
    xs0, ys0 = t * (cols, rows)
    xs1, ys1 = t * (cols + 1, rows + 1)
    cells = []
    for x0, y0, x1, y1 in zip(xs0.ravel(), ys0.ravel(), xs1.ravel(), ys1.ravel()):
        gj = {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
        cells.append(shapely.geometry.shape(to_projected(gj, epsg)))
    cells = np.array(cells, dtype=object)
    counts = np.ma.filled(arr.astype("float64"), np.nan).ravel()
    cell_area = shapely.area(cells)
    in_window = _area_by_cell(cells, window_poly) / cell_area
    out = {"cells_read": int(cells.size), "cells_touching_window": int((in_window > 0).sum()),
           "cells_no_estimate_in_window": int(((in_window > 0) & np.isnan(counts)).sum()),
           "pixel_deg": meta["pixel_deg"],
           "window_total": float(np.nansum(counts * in_window))}
    for name, poly in polygons.items():
        frac = _area_by_cell(cells, poly) / cell_area
        out[name] = float(np.nansum(counts * frac))
    return out


def _area_by_cell(cells: np.ndarray, poly) -> np.ndarray:
    """Area of `poly` inside each cell, pairing cells only with nearby polygon parts (fast for many parts)."""
    parts = shapely.get_parts(shapely.make_valid(poly))
    parts = parts[shapely.area(parts) > 0] if parts.size else parts
    out = np.zeros(len(cells))
    if parts.size == 0:
        return out
    ci, pi = shapely.STRtree(parts).query(cells, predicate="intersects")
    np.add.at(out, ci, shapely.area(shapely.intersection(cells[ci], parts[pi])))
    return out


def dem_on_grid(dem_path, epsg: int, transform, shape, cell_m: float = 30.0):
    """Return (dem10 on the label grid [bilinear], slope_deg on the label grid [from a 30 m reprojection])."""
    t = transform if isinstance(transform, Affine) else Affine(*transform)
    h, w = shape
    x0, y_top = t.c, t.f
    width_m, height_m = w * t.a, h * -t.e
    n30x, n30y = int(np.ceil(width_m / cell_m)), int(np.ceil(height_m / cell_m))
    t30 = from_origin(x0, y_top, cell_m, cell_m)
    with rasterio.open(dem_path) as src:
        dem30 = np.full((n30y, n30x), np.nan, "float64")
        reproject(rasterio.band(src, 1), dem30, dst_transform=t30, dst_crs=f"EPSG:{epsg}",
                  resampling=Resampling.bilinear, dst_nodata=np.nan)
        dem10 = np.full(shape, np.nan, "float64")
        reproject(rasterio.band(src, 1), dem10, dst_transform=t, dst_crs=f"EPSG:{epsg}",
                  resampling=Resampling.bilinear, dst_nodata=np.nan)
    gy, gx = np.gradient(dem30, cell_m)
    slope30 = np.degrees(np.arctan(np.hypot(gx, gy)))
    slope10 = np.full(shape, np.nan, "float64")
    reproject(slope30, slope10, src_transform=t30, src_crs=f"EPSG:{epsg}", dst_transform=t,
              dst_crs=f"EPSG:{epsg}", resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    return dem10, slope10, dem30


def binned_share(values: np.ndarray, selected: np.ndarray, denom_mask: np.ndarray, edges, min_cells: int = 500):
    """Share of denominator cells that are selected, per value bin. Low-coverage bins flagged."""
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        inbin = denom_mask & np.isfinite(values) & (values >= lo) & (values < hi)
        n = int(inbin.sum())
        k = int((inbin & selected).sum())
        rows.append({"bin_low": float(lo), "bin_high": float(hi), "denominator_cells": n, "selected_cells": k,
                     "share": (k / n) if n else None,
                     "quality_flag": "ok" if n >= min_cells else ("unavailable" if n == 0 else "low coverage")})
    return rows


def window_box(transform, shape):
    t = transform if isinstance(transform, Affine) else Affine(*transform)
    return box(t.c, t.f + t.e * shape[0], t.c + t.a * shape[1], t.f)
