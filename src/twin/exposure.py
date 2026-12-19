"""Vector overlap between a selected label class and mapped features, in projected metres (EPSG:32631).

Method (Lekki-STAC/04-DATA-AND-EXPOSURE.md, "First real calculation"):
- Selected cells -> exact pixel-edge polygons (rasterio.features.shapes), dissolved, holes kept.
- Buildings: parts merged by stable ID; counted if overlap area > 0 (edge touches have zero area);
  per-feature overlap fraction; stricter >= 25 % sensitivity; features crossing the window are flagged.
- Roads: all centrelines dissolved (coincident duplicates count once); bridges and tunnels reported
  separately because radar sees the deck, not the ground. Length aligned with the signal != impassable.
Overlap never says a building or road was flooded; it says a mapped feature coincides with a radar signal.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from rasterio.features import shapes
from rasterio.transform import Affine
from rasterio.warp import transform_geom
from shapely import make_valid
from shapely.geometry import LineString, MultiLineString, Polygon, box, mapping, shape
from shapely.ops import linemerge, polygonize, unary_union


def cells_to_polygon(mask: np.ndarray, transform) -> "Polygon":
    """Union of the selected cells as exact grid-edge polygons, in the raster's CRS units."""
    t = transform if isinstance(transform, Affine) else Affine(*transform)
    m = mask.astype("uint8")
    polys = [shape(g) for g, v in shapes(m, mask=m.astype(bool), transform=t, connectivity=4) if v == 1]
    return unary_union(polys) if polys else Polygon()


def window_polygon(shape_hw, transform) -> Polygon:
    t = transform if isinstance(transform, Affine) else Affine(*transform)
    h, w = shape_hw
    x0, y0 = t * (0, 0)
    x1, y1 = t * (w, h)
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def to_projected(geojson_geom: dict, epsg: int) -> dict:
    """WGS84 lon/lat GeoJSON -> projected metres (GDAL; GeoJSON axis order lon, lat)."""
    return transform_geom("EPSG:4326", f"EPSG:{epsg}", geojson_geom)


def to_lonlat(geom, epsg: int) -> dict:
    return transform_geom(f"EPSG:{epsg}", "EPSG:4326", mapping(geom))


@dataclass
class Feature:
    fid: str
    kind: str              # building | road | facility
    geom: object           # shapely, projected metres
    tags: dict


def merge_parts(features: list[Feature]) -> tuple[list[Feature], int]:
    """Merge features sharing an ID (multi-part buildings, duplicate records). Returns (merged, n_merged_away)."""
    groups = defaultdict(list)
    for f in features:
        groups[f.fid].append(f)
    out = []
    for fid, fs in groups.items():
        geom = unary_union([make_valid(f.geom) for f in fs])
        out.append(Feature(fid, fs[0].kind, geom, fs[0].tags))
    return out, len(features) - len(out)


def building_overlap(buildings: list[Feature], signal, window, threshold: float = 0.25) -> tuple[list[dict], dict]:
    """Per-building rows and a summary. Areas in m2 inside the reporting window only."""
    merged, dup = merge_parts(buildings)
    rows = []
    for f in merged:
        g = make_valid(f.geom)
        if g.area <= 0:
            continue
        inside = g.intersection(window)
        if inside.area <= 0:
            continue
        ov = inside.intersection(signal).area
        rows.append({"feature_id": f.fid, "footprint_m2_in_window": inside.area, "overlap_m2": ov,
                     "overlap_fraction": min(1.0, ov / inside.area), "partial_window": inside.area < g.area - 1e-6,
                     "building": f.tags.get("building", "")})
    hit = [r for r in rows if r["overlap_m2"] > 0]
    strict = [r for r in hit if r["overlap_fraction"] >= threshold]
    summary = {"buildings_in_window": len(rows), "duplicate_parts_merged": dup,
               "buildings_overlapping": len(hit), "overlap_m2_total": sum(r["overlap_m2"] for r in hit),
               "footprint_m2_total": sum(r["footprint_m2_in_window"] for r in rows),
               f"buildings_overlap_ge_{int(threshold * 100)}pct": len(strict),
               "partial_window_overlapping": sum(r["partial_window"] for r in hit)}
    return rows, summary


def _lines(g):
    if g.is_empty:
        return []
    if isinstance(g, LineString):
        return [g]
    if isinstance(g, MultiLineString):
        return list(g.geoms)
    return [x for part in getattr(g, "geoms", []) for x in _lines(part)]


def road_overlap(roads: list[Feature], signal, window) -> dict:
    """Metres of mapped centreline inside the window and aligned with the signal (duplicates dissolved)."""
    groups = {"surface": [], "bridge_or_tunnel": []}
    for r in roads:
        elevated = r.tags.get("bridge", "no") not in ("no", "") or r.tags.get("tunnel", "no") not in ("no", "")
        groups["bridge_or_tunnel" if elevated else "surface"].append(r.geom)
    out = {"road_segments_input": len(roads)}
    for name, geoms in groups.items():
        net = unary_union(geoms).intersection(window) if geoms else LineString()
        out[f"{name}_m_in_window"] = net.length
        out[f"{name}_m_in_signal"] = net.intersection(signal).length
    return out


def road_overlap_by_class(roads: list[Feature], signal, window) -> list[dict]:
    by = defaultdict(list)
    for r in roads:
        if r.tags.get("bridge", "no") in ("no", "") and r.tags.get("tunnel", "no") in ("no", ""):
            by[r.tags.get("highway", "unknown")].append(r.geom)
    rows = []
    for cls, geoms in sorted(by.items()):
        net = unary_union(geoms).intersection(window)
        rows.append({"highway": cls, "m_in_window": net.length, "m_in_signal": net.intersection(signal).length})
    return rows


def facility_overlap(facilities: list[Feature], signal, window, boundary_tol_m: float = 0.5) -> tuple[list[dict], dict]:
    """Points: inside signal / ambiguous (within tol of its edge, excluded from definitive counts) / outside.
    Polygons: overlap area > 0. Deduplicated by source ID."""
    merged, dup = merge_parts(facilities)
    rows = []
    edge = signal.boundary
    for f in merged:
        g = f.geom
        if not g.intersects(window):
            continue
        if g.geom_type == "Point":
            if g.distance(edge) <= boundary_tol_m:
                status = "ambiguous (on signal boundary)"
            else:
                status = "inside signal" if signal.contains(g) else "outside signal"
            rows.append({"feature_id": f.fid, "type": f.tags.get("amenity", ""), "method": "point",
                         "status": status, "overlap_m2": ""})
        else:
            inside = g.intersection(window)
            ov = inside.intersection(signal).area
            rows.append({"feature_id": f.fid, "type": f.tags.get("amenity", ""), "method": "polygon",
                         "status": "overlaps signal" if ov > 0 else "outside signal", "overlap_m2": ov})
    summary = {"facilities_in_window": len(rows), "duplicates_merged": dup,
               "definitive_overlapping": sum(r["status"] in ("inside signal", "overlaps signal") for r in rows),
               "ambiguous_boundary": sum(r["status"].startswith("ambiguous") for r in rows)}
    return rows, summary


# --- OpenStreetMap (Overpass JSON with `out geom`) -> Features --------------------------------------

def _ring(coords):
    return [(c["lon"], c["lat"]) for c in coords]


def osm_elements_to_features(elements: list[dict], epsg: int) -> tuple[list[Feature], list[str]]:
    """Convert Overpass elements to projected Features. Returns (features, repair_log)."""
    feats, log = [], []
    for el in elements:
        tags = el.get("tags", {})
        fid = f"osm:{el['type']}/{el['id']}"
        kinds = [k for k, key in (("building", "building"), ("road", "highway"), ("facility", "amenity"))
                 if key in tags]
        for kind in kinds:
            f = _one(el, fid, kind, tags, epsg, log)
            if f is not None:
                feats.append(f)
    return feats, log


def _one(el, fid, kind, tags, epsg, log):
    try:
        if el["type"] == "node":
            gj = {"type": "Point", "coordinates": [el["lon"], el["lat"]]}
        elif el["type"] == "way":
            pts = _ring(el.get("geometry", []))
            if len(pts) < 2:
                log.append(f"{fid}: fewer than 2 points, skipped")
                return None
            closed = pts[0] == pts[-1] and len(pts) >= 4
            if kind == "road":
                gj = {"type": "LineString", "coordinates": pts}
            elif not closed:
                log.append(f"{fid}: unclosed {kind} outline, skipped")
                return None
            else:
                gj = {"type": "Polygon", "coordinates": [pts]}
        elif el["type"] == "relation":
            outer = [LineString(_ring(m["geometry"])) for m in el.get("members", [])
                     if m.get("type") == "way" and m.get("role") == "outer" and len(m.get("geometry", [])) >= 2]
            inner = [LineString(_ring(m["geometry"])) for m in el.get("members", [])
                     if m.get("type") == "way" and m.get("role") == "inner" and len(m.get("geometry", [])) >= 2]
            outer_p = unary_union(list(polygonize(linemerge(outer)))) if outer else Polygon()
            inner_p = unary_union(list(polygonize(linemerge(inner)))) if inner else Polygon()
            g = outer_p.difference(inner_p)
            if g.is_empty:
                log.append(f"{fid}: relation rings did not close, skipped")
                return None
            gj = mapping(g)
        else:
            return None
        geom = shape(to_projected(gj, epsg))
        if not geom.is_valid:
            geom = make_valid(geom)
            log.append(f"{fid}: invalid geometry repaired with make_valid")
        return Feature(fid, kind, geom, tags)
    except (KeyError, ValueError) as e:
        log.append(f"{fid}: {e}")
        return None
