"""Download free context layers for B2 into twin-work/cache/ and write a receipt per source.

NETWORK, free, no account:
  - Copernicus DEM GLO-30 tile N06 E003 (AWS Open Data COG, ~28 MB). DSM: includes buildings and trees.
  - WorldPop Global2 R2025A, Nigeria 2026, constrained, 100 m, people per cell (~158 MB). CC BY 4.0.
Receipts (URL, size, SHA-256, server Last-Modified, licence, attribution) go to docs/twin/sources/.
Usage: .venv/bin/python scripts/fetch_context.py [--only dem|worldpop]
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
SOURCES = {
    "dem": {"source_id": "copdem-glo30-N06E003",
            "provider": "Copernicus DEM GLO-30 via AWS Open Data (copernicus-dem-30m)",
            "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N06_00_E003_00_DEM/"
                   "Copernicus_DSM_COG_10_N06_00_E003_00_DEM.tif",
            "version": "GLO-30 public release (2021/1 distribution on AWS)",
            "license": "Copernicus DEM GLO-30 licence (free use and redistribution with attribution)",
            "attribution": "Copernicus DEM: © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, "
                           "provided under COPERNICUS by the European Union and ESA; all rights reserved",
            "units": "metres", "datum": "EGM2008 geoid (vertical); WGS84 (horizontal)", "resolution": "1 arc-second (~30 m)",
            "quality": "DSM (surface incl. buildings/trees); absolute vertical accuracy spec < 4 m (90% LE)"},
    "worldpop": {"source_id": "worldpop-nga-2026-cn-100m-r2025a",
                 "provider": "WorldPop (University of Southampton), Global2 R2025A",
                 "url": "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2026/NGA/v1/100m/"
                        "constrained/nga_pop_2026_CN_100m_R2025A_v1.tif",
                 "version": "R2025A v1, year 2026 (modelled projection, constrained to built settlement)",
                 "license": "CC BY 4.0", "attribution": "WorldPop (www.worldpop.org), Global2 R2025A",
                 "units": "people per cell (count)", "datum": "WGS84", "resolution": "3 arc-second (~100 m)",
                 "quality": "modelled estimate, not a census; cell-uniform redistribution assumed when intersecting"},
}


def fetch(key: str) -> dict:
    s = dict(SOURCES[key])
    out = ROOT / "twin-work/cache" / key / Path(s["url"]).name
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    h = hashlib.sha256()
    with requests.get(s["url"], stream=True, timeout=120,
                      headers={"User-Agent": "stac-environmental-processor research script"}) as r:
        r.raise_for_status()
        last_mod = r.headers.get("Last-Modified")
        with open(out.with_suffix(".part"), "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                h.update(chunk)
    out.with_suffix(".part").rename(out)
    s.update({"downloaded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "server_last_modified": last_mod, "bytes": out.stat().st_size, "sha256": h.hexdigest(),
              "seconds": round(time.time() - t0, 1), "local_path": out.relative_to(ROOT).as_posix(),
              "redistribution": "raw file not committed; derived summaries and a downsampled terrain mesh may be "
                                "published with attribution"})
    (out.parent / (out.name + ".receipt.json")).write_text(json.dumps(s, indent=2) + "\n")
    (ROOT / "docs/twin/sources").mkdir(parents=True, exist_ok=True)
    (ROOT / f"docs/twin/sources/{s['source_id']}.json").write_text(json.dumps(s, indent=2) + "\n")
    return s


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=list(SOURCES))
    a = ap.parse_args(argv)
    for key in [a.only] if a.only else list(SOURCES):
        s = fetch(key)
        print(f"{s['source_id']}: {s['bytes'] / 1e6:.1f} MB in {s['seconds']} s, sha256 {s['sha256'][:16]}...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
