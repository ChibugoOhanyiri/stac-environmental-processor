"""Half-hourly NASA GPM IMERG V07 rain over the Lekki square, as a series.csv (contract in src/twin/forcing.py).

NETWORK: Earth Engine (the project's free noncommercial account; GEE_PROJECT read from .env by src/preprocess.py,
never printed). Value = area-mean IMERG 'precipitation' (mm/h) over the 5 km square for each 30-minute slot.
IMERG is a ~10 km satellite estimate: it says how wet the area was, not street-level rain, and it is not a
local gauge. Slots that Earth Engine does not return are left out (missing, not dry).
Usage: .venv/bin/python scripts/fetch_imerg_series.py 2026-06-28T00:00:00Z 2026-07-01T06:00:00Z
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from twin import forcing  # noqa: E402


DEFAULT = ("2026-06-28T00:00:00Z", "2026-07-01T06:00:00Z")


def main(start: str, end: str) -> int:
    import ee
    import preprocess
    ee.Initialize(project=preprocess.gee_project())
    item = json.loads((ROOT / "catalog/lekki-5km-2026-06-30-flood/lekki-5km-2026-06-30-flood.json").read_text())
    t, (h, w) = item["properties"]["proj:transform"], item["properties"]["proj:shape"]
    box = ee.Geometry.Rectangle([t[2], t[5] + t[4] * h, t[2] + t[0] * w, t[5]], ee.Projection("EPSG:32631"), False)
    col = (ee.ImageCollection("NASA/GPM_L3/IMERG_V07").filterDate(start.rstrip("Z"), end.rstrip("Z"))
           .select("precipitation"))
    def per(img):
        v = img.reduceRegion(ee.Reducer.mean(), box, 1000).get("precipitation")
        return ee.Feature(None, {"start": img.get("system:time_start"), "end": img.get("system:time_end"),
                                 "id": img.get("system:index"), "v": v})
    feats = ee.FeatureCollection(col.map(per)).getInfo()["features"]
    rows = []
    for f in feats:
        p = f["properties"]
        if p.get("v") is None:
            continue
        s = datetime.fromtimestamp(p["start"] / 1000, timezone.utc)
        e = datetime.fromtimestamp(p["end"] / 1000, timezone.utc)
        rows.append({"station_or_cell": "imerg-mean-lekki5km", "start_utc": forcing.to_iso(s),
                     "end_utc": forcing.to_iso(e), "variable": "precipitation", "value": round(p["v"], 4),
                     "unit": "mm/h", "source_id": "NASA/GPM_L3/IMERG_V07:" + p["id"], "datum": "n/a",
                     "qc": "satellite estimate ~0.1 deg; area mean over 5 km square; not a gauge"})
    forcing.validate_series(rows)
    out = ROOT / "data/context" / f"imerg_v07_lekki5km_{start[:10]}_{end[:10]}.csv"
    with open(out, "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=forcing.SERIES_FIELDS, lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)
    rec = {"source_id": "imerg-v07-lekki5km", "provider": "NASA GPM IMERG V07 Final/Late via Earth Engine",
           "dataset": "NASA/GPM_L3/IMERG_V07", "window_utc": [start, end], "slots": len(rows),
           "retrieved_utc": forcing.to_iso(datetime.now(timezone.utc)), "local_path": out.relative_to(ROOT).as_posix(),
           "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "license": "NASA open data (no restrictions)",
           "attribution": "NASA GPM IMERG V07 (Huffman et al.)", "resolution": "0.1 deg, 30 min"}
    # The flood window keeps the original receipt name; any other window gets its own receipt.
    name = "imerg-v07-lekki5km.json" if (start, end) == DEFAULT else f"imerg-v07-lekki5km_{start[:10]}_{end[:10]}.json"
    (ROOT / "docs/twin/sources" / name).write_text(json.dumps(rec, indent=2) + "\n")
    tot = forcing.window_total(forcing.validate_series(rows), start, end, allow_partial=True)
    print(f"{len(rows)} half-hour slots -> {out.relative_to(ROOT)}; total {tot['covered_depth_mm']:.1f} mm, "
          f"missing {tot['missing_minutes']:.0f} min")
    return 0


if __name__ == "__main__":
    sys.exit(main(*(sys.argv[1:3] or DEFAULT)))
