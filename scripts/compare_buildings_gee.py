"""Independent check of OSM building completeness: Google Open Buildings v3 inside the same 5 km window.

NETWORK: Earth Engine (the project's free noncommercial account, reads GEE_PROJECT from .env; nothing printed).
Only counts and areas are retrieved (no polygons). Writes docs/twin/sources/open-buildings-v3-lekki5km.json.
Open Buildings: CC BY 4.0 / ODbL dual licence; attribution "Google Open Buildings".
Usage: .venv/bin/python scripts/compare_buildings_gee.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    import ee
    import preprocess
    ee.Initialize(project=preprocess.gee_project())
    item = json.loads((ROOT / "catalog/lekki-5km-2026-06-30-flood/lekki-5km-2026-06-30-flood.json").read_text())
    t = item["properties"]["proj:transform"]
    h, w = item["properties"]["proj:shape"]
    x0, y1 = t[2], t[5]
    x1, y0 = x0 + t[0] * w, y1 + t[4] * h
    proj = ee.Projection("EPSG:32631")
    window = ee.Geometry.Rectangle([x0, y0, x1, y1], proj, False)
    fc = ee.FeatureCollection("GOOGLE/Research/open-buildings/v3/polygons").filterBounds(window)
    centre_in = fc.filter(ee.Filter.bounds(window))  # same as filterBounds; centroid test below

    def stats(col):
        col = col.map(lambda f: f.set("inside", f.geometry().centroid(1).intersects(window, 1)))
        col = col.filter(ee.Filter.eq("inside", True))
        return {"count": col.size(), "area_m2": col.aggregate_sum("area_in_meters")}

    out = ee.Dictionary({"all": stats(centre_in), "conf_ge_0_75": stats(centre_in.filter(ee.Filter.gte("confidence", 0.75)))}).getInfo()
    rec = {"source_id": "open-buildings-v3-lekki5km", "provider": "Google Open Buildings v3 (Earth Engine "
           "GOOGLE/Research/open-buildings/v3/polygons)", "version": "v3 (imagery up to ~2022/2023)",
           "retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "method": "buildings whose centroid lies in the 5 km EPSG:32631 window; count and sum of area_in_meters",
           "result": out, "license": "CC BY 4.0 or ODbL v1.0 (user's choice)", "attribution": "Google Open Buildings",
           "use": "completeness reference for OSM and an independent second building layer for the overlap range"}
    if "--polygons" in sys.argv:
        rec["polygons"] = fetch_polygons(ee, fc, x0, y0, proj)
    (ROOT / "docs/twin/sources/open-buildings-v3-lekki5km.json").write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps(out, indent=1))
    return 0


def fetch_polygons(ee, fc, x0, y0, proj, tile_m=1000, n=5):
    """Download polygons (confidence >= 0.75) in 1 km tiles by centroid, so each request stays < 5000 features.
    Saved to twin-work/cache/open_buildings/ (git-ignored) with SHA-256."""
    import hashlib
    feats = []
    for i in range(n):
        for j in range(n):
            tile = ee.Geometry.Rectangle([x0 + i * tile_m, y0 + j * tile_m, x0 + (i + 1) * tile_m,
                                          y0 + (j + 1) * tile_m], proj, False)
            col = (fc.filter(ee.Filter.gte("confidence", 0.75))
                   .map(lambda f: f.set("c_in", f.geometry().centroid(1).intersects(tile, 1)))
                   .filter(ee.Filter.eq("c_in", True)).select(["full_plus_code", "confidence", "area_in_meters"]))
            got = col.getInfo()["features"]
            feats += got
            print(f"tile {i},{j}: {len(got)}")
    body = json.dumps({"type": "FeatureCollection", "features": feats}).encode()
    out = ROOT / "twin-work/cache/open_buildings/open_buildings_v3_lekki5km_conf075.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(body)
    return {"local_path": out.relative_to(ROOT).as_posix(), "features": len(feats), "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(), "filter": "confidence >= 0.75, centroid in window"}


if __name__ == "__main__":
    sys.exit(main())
