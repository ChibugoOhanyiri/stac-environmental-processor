"""B3: export public-safe, reviewed derivatives for the static twin viewer (web/twin/).

Writes JS data files (window.TWIN_*) so the 2D view works even from file://, plus terrarium terrain tiles
(Web Mercator PNG) for the 3D view, which needs a local web server. Everything is derived and aggregated:
no raw extracts, no absolute paths, no credentials.
"""
from __future__ import annotations

import json
import math
import warnings
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject

from twin.exposure import to_lonlat

R_EARTH = 6378137.0


def _round(obj, nd=6):
    if isinstance(obj, (list, tuple)):
        return [_round(x, nd) for x in obj]
    return round(obj, nd) if isinstance(obj, float) else obj


def geom_lonlat(geom, epsg: int) -> dict:
    g = to_lonlat(geom, epsg)
    return {"type": g["type"], "coordinates": _round(g["coordinates"])}


def lengths_in(signal, geoms: np.ndarray) -> np.ndarray:
    """Length of each line geometry inside `signal`, pairing only with nearby signal parts."""
    out = np.zeros(len(geoms))
    if signal.is_empty or len(geoms) == 0:
        return out
    parts = shapely.get_parts(signal)
    gi, pj = shapely.STRtree(parts).query(geoms, predicate="intersects")  # (index into geoms, index into parts)
    np.add.at(out, gi, shapely.length(shapely.intersection(geoms[gi], parts[pj])))
    return out


def area_fractions(signal, geoms: np.ndarray) -> np.ndarray:
    """Share of each polygon's area inside `signal` (0..1), pairing only with nearby signal parts."""
    out = np.zeros(len(geoms))
    if signal.is_empty or len(geoms) == 0:
        return out
    parts = shapely.get_parts(signal)
    gi, pj = shapely.STRtree(parts).query(geoms, predicate="intersects")
    np.add.at(out, gi, shapely.area(shapely.intersection(geoms[gi], parts[pj])))
    return np.minimum(1.0, out / np.maximum(shapely.area(geoms), 1e-9))


def gap_fill(extra: np.ndarray, base: np.ndarray, max_shared: float = 0.2) -> np.ndarray:
    """Boolean mask of `extra` polygons that do not duplicate `base`: less than `max_shared` of their
    area is covered by base polygons."""
    covered = np.zeros(len(extra))
    if len(base) and len(extra):
        ei, bj = shapely.STRtree(base).query(extra, predicate="intersects")
        np.add.at(covered, ei, shapely.area(shapely.intersection(extra[ei], base[bj])))
    return covered / np.maximum(shapely.area(extra), 1e-9) < max_shared


def radar_peak(geoms, vv: np.ndarray, transform) -> np.ndarray:
    """Brightest radar backscatter (dB) in any grid cell each footprint touches; NaN where no cell was observed.

    Buildings return radar strongly (walls and ground act as a corner reflector), open sand and water do not,
    so a footprint whose brightest cell is darker than typical open ground shows no radar sign of a structure
    on the date of `vv`. This is evidence, not proof: very small or low structures can be missed.
    """
    from affine import Affine
    from rasterio.features import rasterize

    inv = ~transform
    H, W = vv.shape
    out = np.full(len(geoms), np.nan)
    for i, g in enumerate(geoms):
        if g is None or g.is_empty:
            continue
        minx, miny, maxx, maxy = g.bounds
        ca, ra = inv * (minx, maxy)
        cb, rb = inv * (maxx, miny)
        r0, c0 = max(int(np.floor(min(ra, rb))) - 1, 0), max(int(np.floor(min(ca, cb))) - 1, 0)
        r1, c1 = min(int(np.ceil(max(ra, rb))) + 2, H), min(int(np.ceil(max(ca, cb))) + 2, W)
        if r1 <= r0 or c1 <= c0:
            continue
        m = rasterize([(g, 1)], out_shape=(r1 - r0, c1 - c0), transform=transform * Affine.translation(c0, r0),
                      all_touched=True, dtype="uint8").astype(bool)
        v = vv[r0:r1, c0:c1][m]
        v = v[np.isfinite(v)]
        if v.size:
            out[i] = float(v.max())
    return out


def building_height(tags: dict) -> tuple[float, str]:
    """Height for display only. Never used in any calculation."""
    h = tags.get("height", "").replace("m", "").strip()
    try:
        if h:
            return float(h), "OSM height tag"
    except ValueError:
        pass
    lv = tags.get("building:levels", "").strip()
    try:
        if lv:
            return 3.0 * float(lv), "inferred: 3 m x OSM building:levels"
    except ValueError:
        pass
    return 6.0, "inferred: 6 m default (no height or levels mapped)"


def write_js(path: Path, var: str, obj) -> int:
    body = f"window.{var} = " + json.dumps(obj, separators=(",", ":")) + ";\n"
    path.write_text(body, encoding="utf-8")
    return len(body)


# --- terrarium tiles --------------------------------------------------------------------------------

def lonlat_to_tile(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def tile_bounds_3857(x, y, z):
    size = 2 * math.pi * R_EARTH / 2 ** z
    minx = -math.pi * R_EARTH + x * size
    maxy = math.pi * R_EARTH - y * size
    return minx, maxy - size, minx + size, maxy


def terrarium_tiles(dem_path: Path, out_dir: Path, bbox_lonlat, zooms=range(11, 16)) -> int:
    """Encode DEM heights as Terrarium RGB: h = R*256 + G + B/256 - 32768. Returns tile count."""
    w, s, e, n = bbox_lonlat
    count = 0
    with rasterio.open(dem_path) as src:
        for z in zooms:
            x0, y0 = lonlat_to_tile(w, n, z)
            x1, y1 = lonlat_to_tile(e, s, z)
            for x in range(x0, x1 + 1):
                for y in range(y0, y1 + 1):
                    b = tile_bounds_3857(x, y, z)
                    h = np.full((256, 256), np.nan, "float32")
                    reproject(rasterio.band(src, 1), h, dst_transform=from_bounds(*b, 256, 256),
                              dst_crs="EPSG:3857", resampling=Resampling.bilinear, dst_nodata=np.nan)
                    h = np.nan_to_num(h, nan=0.0) + 32768.0
                    r = np.floor(h / 256)
                    g = np.floor(h - r * 256)
                    bl = np.floor((h - np.floor(h)) * 256)
                    rgb = np.stack([r, g, bl]).clip(0, 255).astype("uint8")
                    p = out_dir / str(z) / str(x) / f"{y}.png"
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with warnings.catch_warnings():   # plain PNG tiles carry no geotransform by design
                        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
                        with rasterio.open(p, "w", driver="PNG", width=256, height=256, count=3, dtype="uint8") as dst:
                            dst.write(rgb)
                    count += 1
    for aux in out_dir.rglob("*.aux.xml"):
        aux.unlink()
    return count
