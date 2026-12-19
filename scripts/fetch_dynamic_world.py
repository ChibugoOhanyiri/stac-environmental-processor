"""Fetch Google Dynamic World "built-up" evidence for the V1 grid (second, independent building check, T12).

Dynamic World V1 (GOOGLE/DYNAMICWORLD/V1) labels every 10 m Sentinel-2 pixel with land-cover probabilities.
For each grid cell this writes, over the chosen window:
  band 1 built_mean  - mean probability of "built" over clear observations (0..1)
  band 2 built_share - share of clear observations whose top label is "built" (0..1)
  band 3 n_obs       - number of clear observations
Free (Earth Engine noncommercial); uses the project in GEE_PROJECT via src/preprocess.py (never printed).

Usage: .venv/bin/python scripts/fetch_dynamic_world.py --start 2026-05-01 --end 2026-11-01
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import preprocess  # noqa: E402

GRID = {"x0": 557210.0, "y0": 714930.0, "width": 500, "height": 500, "pixel_m": 10.0}
CRS = "EPSG:32631"
NODATA = -9999.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2026-05-01")
    ap.add_argument("--end", default="2026-11-01")
    a = ap.parse_args(argv)
    import ee
    import numpy as np

    ee.Initialize(project=preprocess.gee_project())
    x1 = GRID["x0"] + GRID["width"] * GRID["pixel_m"]
    y1 = GRID["y0"] - GRID["height"] * GRID["pixel_m"]
    region = ee.Geometry.Rectangle([GRID["x0"], y1, x1, GRID["y0"]], ee.Projection(CRS), False)
    col = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterBounds(region).filterDate(a.start, a.end)
    n_images = col.size().getInfo()
    dates = sorted(set(col.aggregate_array("system:index").getInfo()))
    if n_images == 0:
        print("no Dynamic World images in the window", file=sys.stderr)
        return 1
    built_mean = col.select("built").mean().rename("built_mean")
    built_share = col.select("label").map(lambda im: im.eq(6).rename("is_built")).mean().rename("built_share")
    n_obs = col.select("label").count().rename("n_obs")
    img = ee.Image.cat([built_mean, built_share, n_obs]).unmask(NODATA).toFloat()
    data = preprocess.fetch_pixels(ee, img, ["built_mean", "built_share", "n_obs"], GRID, CRS)
    out = ROOT / "outputs/aligned" / f"lagos-lekki-5km-dynamicworld-built_{a.start}_{a.end}.tif"
    preprocess.save_geotiff(out, data, ["built_mean", "built_share", "n_obs"], GRID, CRS, NODATA)
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    nobs = data[2][data[2] != NODATA]
    manifest = {
        "source": "GOOGLE/DYNAMICWORLD/V1 (Brown et al. 2022, CC BY 4.0), Earth Engine",
        "window": [a.start, a.end], "images": n_images, "image_ids": dates,
        "grid": GRID, "crs": CRS, "output": str(out.relative_to(ROOT)), "sha256": sha,
        "n_obs_per_cell": {"min": float(nobs.min()), "median": float(np.median(nobs)), "max": float(nobs.max())},
        "fetched_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out.with_suffix(".json")).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: {n_images} images; clear observations per cell min/median/max "
          f"{manifest['n_obs_per_cell']['min']:.0f}/{manifest['n_obs_per_cell']['median']:.0f}/{manifest['n_obs_per_cell']['max']:.0f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
