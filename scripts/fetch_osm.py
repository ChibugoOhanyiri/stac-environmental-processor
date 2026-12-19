"""Download a dated OpenStreetMap extract (buildings, roads, schools/clinics/hospitals) for the Lekki square.

NETWORK: one request to the public Overpass API (free, no account). Data © OpenStreetMap contributors, ODbL 1.0.
The raw extract stays in twin-work/cache/osm/ (git-ignored). A small receipt with its SHA-256 and the OSM
database timestamp is written beside it and copied to docs/twin/sources/.
Usage: .venv/bin/python scripts/fetch_osm.py [--pad-deg 0.002]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://overpass-api.de/api/interpreter"
AMENITIES = "school|college|university|kindergarten|hospital|clinic|doctors|health_post"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pad-deg", type=float, default=0.002, help="margin around the square (~220 m)")
    ap.add_argument("--item", default="catalog/lekki-5km-2026-06-30-flood/lekki-5km-2026-06-30-flood.json")
    a = ap.parse_args(argv)
    w, s, e, n = json.loads((ROOT / a.item).read_text())["bbox"]
    s, w, n, e = s - a.pad_deg, w - a.pad_deg, n + a.pad_deg, e + a.pad_deg
    bb = f"{s:.6f},{w:.6f},{n:.6f},{e:.6f}"
    query = (f'[out:json][timeout:180];(way["building"]({bb});relation["building"]({bb});'
             f'way["highway"]({bb});nwr["amenity"~"^({AMENITIES})$"]({bb}););out body geom;')
    started = time.time()
    for attempt in range(3):
        r = requests.post(ENDPOINT, data={"data": query}, timeout=240,
                          headers={"User-Agent": "stac-environmental-processor research script"})
        if r.status_code in (429, 504):
            wait = int(r.headers.get("Retry-After", 30))
            print(f"Overpass busy ({r.status_code}); waiting {wait}s (attempt {attempt + 1}/3)")
            time.sleep(wait)
            continue
        r.raise_for_status()
        break
    else:
        print("Overpass still busy after 3 attempts; try later.", file=sys.stderr)
        return 1
    body = r.content
    data = json.loads(body)
    base = data.get("osm3s", {}).get("timestamp_osm_base", "unknown")
    stamp = base.replace(":", "").replace("-", "")[:15] or "unknown"
    out_dir = ROOT / "twin-work/cache/osm"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / f"lekki5km_osm_{stamp}.json"
    raw.write_bytes(body)
    kinds = {}
    for el in data["elements"]:
        t = el.get("tags", {})
        k = "building" if "building" in t else "highway" if "highway" in t else "amenity" if "amenity" in t else "other"
        kinds[k] = kinds.get(k, 0) + 1
    receipt = {"source_id": f"osm-lekki5km-{stamp}", "provider": "OpenStreetMap via Overpass API",
               "url": ENDPOINT, "query": query, "osm_database_timestamp_utc": base,
               "downloaded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "bbox_wsen": [w, s, e, n], "bytes": len(body), "seconds": round(time.time() - started, 1),
               "sha256": hashlib.sha256(body).hexdigest(), "element_counts": kinds,
               "local_path": raw.relative_to(ROOT).as_posix(),
               "license": "ODbL 1.0", "attribution": "© OpenStreetMap contributors",
               "redistribution": "Raw extract not committed. Published outputs are aggregate counts/lengths "
                                 "(Produced Work, attribution required) and a few example feature IDs."}
    (raw.with_suffix(".receipt.json")).write_text(json.dumps(receipt, indent=2) + "\n")
    (ROOT / "docs/twin/sources").mkdir(parents=True, exist_ok=True)
    (ROOT / f"docs/twin/sources/{receipt['source_id']}.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({k: receipt[k] for k in ("source_id", "osm_database_timestamp_utc", "bytes", "element_counts",
                                               "local_path")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
