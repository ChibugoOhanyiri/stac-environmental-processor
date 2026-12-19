# A0 audit: state of the checkout before the twin work

Run 2026-12-12 (UTC ~16:45) on the Mac, by Claude (AI) in a session with Chibugo. Read-only except for one
search-only Earth Engine dry run, which writes a receipt into the git-ignored `outputs/aligned/`.

## Checkout
| Item | Observed |
|---|---|
| Repository | `ChibugoOhanyiri/stac-environmental-processor-dev` (private working repo; the public copy is made by `scripts/export_public.py`) |
| Branch / commit | `main` at `33de2300d94ae8866a39362587f87ee71e8e603b`, in sync with origin |
| Dirty paths | only `Lekki-STAC-Engineering-Kit.zip` (untracked; now git-ignored) |
| Twin work branch | `twin/r1` created locally from `33de230` |
| Kit location | `../Lekki-STAC/` (sibling folder, unzipped unchanged) |
| Python | `.venv/bin/python` = 3.13.16 (Homebrew), system `python3` = 3.9.6 |
| `outputs/` | symlink to `../stac-outputs` (not followed or modified) |
| Machine | 24 GB RAM, 694 GB free disk |
| Spend | $0 so far (cost-ledger.csv). No paid service used in this session |

## Baseline commands
| Command | Result |
|---|---|
| `python3 ../Lekki-STAC/checks/probe.py .` | exit 0; all 4 items' labels and receipts present; `Review: []` |
| `python3 ../Lekki-STAC/checks/oracle.py` | `SYNTHETIC ONLY {"footprint_m2": 54, "rain_m3": 5000.0, "road_m": 20, "selected_m2": 200, "unique_buildings": 2}` |
| `.venv/bin/python -m unittest discover -s tests -v` | **48 tests OK** (0.09 s). Matches the 48 recorded in RELEASE_CHECKLIST.md |
| `.venv/bin/python src/preprocess.py --config configs/case_lekki5km.json --dry-run` | exit 0, 7 s, network (Earth Engine search only, free). Finds 1 event picture (20260630T052917) and 3 August reference pictures, same as the receipts. Writes a dry-run receipt to `outputs/aligned/` |

Tests were inspected before running: the only network-facing code (`test_discovery.py`, `test_preprocess.py`) is mocked.

## Hashes
`docs/twin/baseline_hashes.json` holds SHA-256 of the 68 tracked files under `catalog/`, `evidence/`, `web/`,
`evaluation/` at `33de230`. `scripts/twin.py audit` re-checks them; on 2026-12-12 it reported 0 changed.

## Local-only assets present (git-ignored, under ../stac-outputs)
- `aligned/`: event + reference rasters for the event, the follow-up, both controls, the dry-season variants, and the JRC water-occurrence layer (`lagos-lekki-5km-2026-06-30_jrc_water_occurrence.tif`, SHA-256 matches its receipt).
- `cog/`: COG copies linked from the Items as `event_backscatter` / `reference_backscatter`.
- These raw arrays make the 9-setting sensitivity and the shift test possible from source (not from the classified image).

## Differences between the kit's expectations and what was found
| Expected (kit 02-BASELINE) | Observed | Impact | Next action |
|---|---|---|---|
| 48 offline tests historically | 48 pass today | none | new tests are added on top (now 79) |
| README may hold stale status | README line 16 says "viewer not deployed; repository private". The live site returned HTTP 200 on 2026-12-12 and the public repo exists since 2026-11-08 | public text understates status | fix in the B4 README update |
| Legacy viewer percentages use total pixels | Confirmed: `scripts/build_viewer.py` divides by all 250,000 pixels; the M3 CSV `pct_of_area` does too | the headline "about 10% of land" was not computed on land | A1 reconciles both (see STATUS.md, A1) |
| Reference is the August median, after the June event | Confirmed in every Item (`lekki:reference_window` 2026-08-01..09-01) | June and July comparisons are retrospective | A1 labels this per Item; prospective mode rejects it |
| Copied JSON in `web/data` may have broken relative links | Not used: the twin reads the original Items in `catalog/` only | none | — |
| Item footprints | Item geometry is the lon/lat envelope of the projected square, not the reprojected square | small (≤ a few metres at the corners) | twin computes in EPSG:32631 and never uses the envelope for area |

## Blockers found
None for A1/B1. For later tickets: no surveyed terrain, drainage, timed rain gauge or lagoon stage data are in the repository (see C0).
