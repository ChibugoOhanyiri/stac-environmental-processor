# Twin runbook (local, Mac)

All commands from the repository root. Python: `.venv/bin/python` (3.13). Install: `.venv/bin/python -m pip install -r requirements.txt`.

## Fetch inputs (network, free, no new accounts)
| Step | Command | Writes | Size / time (2026-12-12) |
|---|---|---|---|
| OSM extract | `.venv/bin/python scripts/fetch_osm.py` | twin-work/cache/osm/ + docs/twin/sources/osm-*.json | 9.2 MB, ~1 min |
| DEM + WorldPop | `.venv/bin/python scripts/fetch_context.py` | twin-work/cache/dem, worldpop + receipts | 28 + 158 MB, ~5 min |
| Open Buildings | `.venv/bin/python scripts/compare_buildings_gee.py --polygons` | twin-work/cache/open_buildings + receipt | 11 MB, ~4 min, Earth Engine (free noncommercial project in .env) |

A new OSM extract gets a new date-stamped source ID: update `osm_receipt` in configs/twin/lekki.json to use it. Receipts pin SHA-256; a changed file fails loudly.

## Run (offline)
```sh
.venv/bin/python scripts/twin.py audit        # V1 files unchanged (exit 1 if any changed)
.venv/bin/python scripts/twin.py inventory    # A1  (~0.2 s)
.venv/bin/python scripts/twin.py exposure     # B1  (~3 s)
.venv/bin/python scripts/twin.py context      # B2  (~6 s; needs outputs/aligned raw arrays)
.venv/bin/python scripts/twin.py verify --run RUN_ID
.venv/bin/python -m unittest discover -s tests
```
Re-running with the same inputs and code prints "Same inputs already recorded" and writes nothing.

## Recovery
Runs are written to `twin-work/staging/` and moved into `twin-work/runs/` only after every checksum verifies. A failed run leaves no partial directory. A corrupted run is detected by `verify` and rebuilt on the next run (the bad copy is kept aside with a `.bad-` suffix). Pointers in `twin-work/pointers/` keep the previous run for rollback.

## Rain series and solver checks (C1)
```sh
# Rain (network; Earth Engine sign-in; free): writes data/context/imerg_v07_lekki5km_*.csv + receipt
.venv/bin/python scripts/fetch_imerg_series.py
# Model environment (once, ~2.5 min download, separate from .venv)
python3 -m venv .venv-model && .venv-model/bin/pip install -r requirements-model.txt
# Synthetic solver checks (offline, < 10 s): expect 10 PASS lines
.venv-model/bin/python scripts/c1_solver_checks.py --out docs/twin/evidence/c1_solver_checks.json
```
SWMM (pyswmm) installs but is killed by macOS when its solver loads (exit 137); see docs/twin/MODEL-GATE.md.

## Refresh the observation history (D1, manual, offline)
```sh
.venv/bin/python scripts/twin.py refresh --candidates evidence/LIVE_2026_RADAR_SUMMARY.json --dry-run   # plan only
.venv/bin/python scripts/twin.py refresh --candidates evidence/LIVE_2026_RADAR_SUMMARY.json             # record new state
```
The candidates file is a saved STAC search summary (make a fresh one with `scripts/discover_scenes.py`, network, free). Recorded scenes stay "discovered" until processed into labels with Earth Engine. Failures go to `twin-work/logs/refresh_failures.jsonl`; the previous state stays current. Undo: `records.rollback_pointer(work, "observations")`. No scheduler is enabled.

## Process a new scene, add its rain, review (D1/D2; Earth Engine sign-in; free)
```sh
# 1. Copy configs/twin/newscene_2026-12-03.json to a new card with the scene's date, then preprocess with Earth Engine
#    (same recipe and 10 m grid as V1; writes outputs/aligned/run-manifest_*_lagos-lekki-5km-newscene-<date>.json)
# 2. Label it with the unchanged V1 rules (offline)
.venv/bin/python scripts/twin.py process-scene --receipt outputs/aligned/run-manifest_<time>_lagos-lekki-5km-newscene-<date>.json
# 3. Rain in the 48 h before the pass (network): writes data/context/imerg_v07_lekki5km_<start>_<end>.csv + receipt
.venv/bin/python scripts/fetch_imerg_series.py --start <date-2>T00:00:00Z --end <date>T06:00:00Z
# 4. Rebuild viewer data, then the review queue
.venv/bin/python scripts/twin.py web
.venv/bin/python scripts/twin.py review     # writes docs/twin/REVIEW-QUEUE.md; decisions go in docs/twin/review/feedback.csv
```

## Building presence checks (T11/T12)
`scripts/fetch_dynamic_world.py` (Earth Engine, free) writes the Dynamic World "built" raster; `configs/twin/lekki.json` `presence_check` points `twin.py web` at it and at the August VV reference. Optional accuracy check: double-click `docs/twin/building_check/check.html` (made by `scripts/building_check_sample.py page`; needs internet for the map), answer Building / No building / Can't tell for 200 footprints (keys Y/N/U; answers kept in the browser), press Download answers, then `.venv/bin/python scripts/building_check_sample.py score ~/Downloads/building_check_labels.csv`. Do not open key.csv before labelling.

## Demo recording
docs/twin/media/lekki-twin-demo.mp4 (33 s, silent) was assembled with ffmpeg from timed browser screenshots of the local viewer. To remake it, capture new screenshots and run ffmpeg's concat demuxer with per-frame durations.
