# Lekki delivery record
Updated 2026-12-14 (UTC) · owner Chibugo Ohanyiri · branch `twin/r1` · base commit `33de230` · current release: V1 public; R1 candidate staged locally · local preview: `python3 -m http.server 8765 --bind 127.0.0.1 --directory web` then http://127.0.0.1:8765/twin/

States: PASS, FAIL, BLOCKED, UNVERIFIED. A fixture pass closes only a fixture test.

| Ticket | State | Command and result | Evidence path | Missing input | Next step |
|---|---|---|---|---|---|
| A0 | PASS | probe exit 0; 48/48 old tests; dry run finds 1+3 pictures; 68 V1 files hashed | docs/twin/audit.md, docs/twin/baseline_hashes.json | — | — |
| A1 | PASS | `scripts/twin.py inventory` → 4 Items read, counts reconciled with Item properties, denominators per zone; damaged inputs fail (tests) | twin-work/runs/a1-*/ (inventory.json, metrics.csv, grid.json); tests/twin_tests/test_a1_ingest.py | — | — |
| B1 | PASS | `scripts/twin.py exposure` → OSM buildings/roads × radar brightening for all 4 dates; oracle matched; demo building + crops | twin-work/runs/b1-*/ (exposure_summary.csv, buildings_overlapping.csv, roads_by_class.csv, demo_building.json, crops/*.svg) | — | — |
| B2 | PASS | `scripts/twin.py context` → second building source, WorldPop, DSM/slope bins, 9-setting sensitivity from source arrays (V1 labels reproduced exactly), 1-cell shift, data-gap report | twin-work/runs/b2-*/ (sensitivity.csv, shift_test.csv, population.csv, terrain_bins.csv, slope_bins.csv, completeness.json, DATA_GAPS.md) | facilities too sparse in OSM (shown unavailable) | — |
| B3 | PASS (desktop Chrome) | `scripts/twin.py web` → web/twin/ (split 2D compare synced, 3D terrain + extruded buildings, inspector, source links). Changing the left date from 30 Jun to 22 Sep updated table (9.42% → 0.71%; 1,490 → 167 buildings), map, label and URL together (checked in Chrome 2026-12-12) | web/twin/index.html, web/twin/data/ | — | phone layout, no-WebGL fallback and keyboard-only pass not yet checked in a browser (UNVERIFIED) |
| B4 | PASS (local) | `scripts/twin.py bundle` → allowlist + secret-pattern + broken-link scan clean; checksummed release copy in twin-work/runs/r1-*; printable report web/twin/report.html | twin-work/runs/r1-*/, tests/twin_tests/test_b4_release.py | — | clean-clone smoke test; README section; publishing needs Chibugo's approval |
| C0 | PASS (gate filled; result: not ready) | Inventory of terrain, drains, rain, lagoon stage, observations → only synthetic and hypothetical modelling allowed | docs/twin/MODEL-GATE.md, docs/twin/ACQUISITION-REQUESTS.md (drafts, not sent) | bare-earth survey, drains, lagoon stage, timed depths | Chibugo decides whether to send requests |
| C1 | PASS (synthetic) | `.venv-model/bin/python scripts/c1_solver_checks.py --out docs/twin/evidence/c1_solver_checks.json` → 10/10 PASS (dry, flat closed basin = 720 m³ by hand, sloped drain, budget < 1%, grid ×2 and half time step < 0.1% change, downstream stage rise). Rain conversions tested (tests/twin_tests/test_c1_forcing.py); IMERG series 156 half-hours, no gaps | docs/twin/evidence/c1_solver_checks.json, data/context/imerg_v07_*.csv | SWMM BLOCKED on this Mac (exit 137) | C2 hypothetical runs only |
| D1 (cycle 1) | PASS (offline) | `scripts/twin.py refresh --candidates evidence/LIVE_2026_RADAR_SUMMARY.json` → 13 real saved scenes: 10 incompatible (other satellite, lane or footprint), 2 revised (30 Jun and 12 Jul: Copernicus archive product IDs differ from the Earth Engine copies V1 used; flagged for review, case labels unchanged), 1 late (18 Jun). Same input again → same state, nothing duplicated. Tests: duplicate, revised, late, incompatible, malformed, bad checksum, stale by age, failed update keeps last good state and logs it, rollback, corrupted history refused (13 tests) | twin-work/runs/d1-*/ (observations.json, refresh_plan.json); tests/twin_tests/test_d1_refresh.py | processing a new scene into labels needs Earth Engine (not automated); two real network refreshes not yet done | D2 after C4 |
| C2 | PASS (hypothetical) | `scripts/twin.py c2-inputs` → `.venv-model/bin/python scripts/c2_hypothetical.py ...` (6 runs) → `scripts/twin.py c2-export`: S1 100 mm/6 h, S2 lagoon +0.5 m, roughness, half rain, 100/50/20 m grids; every water budget closes (residual 0); land ≥ 10 cm at peak 21.1–24.6% across grids (resolution-dependent depths reported); model-wet vs radar agreement barely above chance (negative finding) | twin-work/runs/c2-*/ (scenarios.csv, radar_vs_model.csv, ledgers/); docs/twin/RESULTS.md | no real boundary or drain data: hypothetical mode only | — |
| C3 | GAP (closed by decision T13) | — | DECISIONS.md T13 | timed independent observations, lagoon stage, drains, bare-earth terrain: none public | none; Chibugo chose not to send data requests |
| C4 | PASS (local, partial) | Simulate view in web/twin: scenario picker, hour slider, separate model and radar timestamps, depth classes, budget figures; event replay disabled (C3 blocked) | web/twin/index.html, web/twin/data/sim.js | water-surface rendering in 3D, uncertainty bands per cell | — |
| D1 | PASS (2 real refresh cycles of metadata) | cycle 2 (live CDSE search 2026-12-13) recorded 6 new S1D track-95 scenes (4 Oct – 3 Dec); history state d1-1a1de595fbca, previous kept; stale flag correctly raised; then the 3 Dec scene was processed into labels with the unchanged rules (`scripts/twin.py process-scene`, run d1-62c1bc21a6dc: 0.98% east, 1.01% whole) and the history became fresh; shown in the viewer as a fifth date. Later the other 5 scenes (4 Oct – 21 Nov) were processed the same way (runs d1-1a9e29bf89fc, d1-827e3f7e0165, d1-ec311f3d0511, d1-781c965eb97d, d1-508161580e90); the viewer has 10 dates | evidence/LIVE_2026-12-13_RADAR_SUMMARY.json; twin-work/runs/d1-62c1bc21a6dc/ | scheduler disabled by design | — |
| D2 | PASS (local) | `scripts/twin.py review` → run d2-ed0e4b3f3d6b: 5 items (new scenes, 28 Oct unusual result, model status, building check), 4 closed by decisions in docs/twin/review/feedback.csv, 1 open (28 Oct deferred); C2 runs still valid (terrain checksum unchanged); 6 tests | docs/twin/REVIEW-QUEUE.md, docs/twin/review/feedback.csv, tests/twin_tests/test_d2_review.py | — | — |
| D3 | GAP (closed by decision T13) | — | DECISIONS.md T13, docs/twin/LIMITATIONS.md | held-out independent observations do not exist | none; publishing the public copy still needs Chibugo's yes |

## C1 result: rain timing (NASA IMERG V07, real data)
Area-mean satellite rain over the square, 28 Jun 00:00 – 1 Jul 06:00 UTC: 89.2 mm in total. 48 h before the radar pass (05:29 UTC 30 Jun): 48.2 mm (matches the V1 figure of 48 mm); 24 h before: 5.6 mm; 6 h before: 1.0 mm. The heaviest half-hour (7.2 mm/h) started 08:00 UTC, about 2.5 h **after** the pass. So the radar saw the city after two days of rain but before the worst burst that morning. Gross rain volume over 25 km² in the 48 h: about 1.2 million m³ (volume of rain falling, not water on streets). IMERG is a ~11 km satellite estimate, not a gauge.

## A1 result: denominator reconciliation (real data, run a1-*)
Radar brightening ("land got louder", code 3) on the whole 5 km square:

| Date (WAT) | Role | Brightening cells | ÷ all 250,000 cells (V1 viewer) | ÷ observed land 220,722 cells | Reference vs event |
|---|---|---|---|---|---|
| 30 Jun 06:29 | flood day | 20,781 | 8.31% | **9.42%** | after event (retrospective) |
| 12 Jul 06:29 | next heavy rain | 20,970 | 8.39% | 9.50% | after event (retrospective) |
| 10 Sep 06:29 | wet control | 1,903 | 0.76% | 0.86% | before event |
| 22 Sep 06:29 | dry control | 1,578 | 0.63% | 0.71% | before event |

Test side (east; threshold numbers set without it, smoothing window chosen on the whole area, S29), flood day: 11,179 cells = 9.39% of all 119,000 cells (the figure in the M3 CSV) = **9.84% of 113,610 observed land cells**. The README phrase "about 10% of land" is therefore correct to the stated precision; the V1 viewer's "% louder" divides by all cells including water and should be read as "% of the square". The 2026-11 tuning notes (0.96% / 0.55% on practice land) already used the land denominator; A1 reproduces them exactly.

**Plain-English denominator:** "share of land" = brightened land cells ÷ cells that are land (never water in 38 years of JRC records) and were seen by the satellite on both dates. Water cells cannot "brighten" under the V1 rules, so leaving them in the denominator makes the share look smaller.

## B1 result: mapped features overlapping radar brightening (real data, run b1-*)
OSM extract dated 2026-12-12 (contemporary screening, not the June 2026 built environment).

| Date | OSM buildings overlapping (of 11,920) | ≥25% of footprint | Footprint overlap (m²) | Vehicle road aligned (m, of 340,706) |
|---|---|---|---|---|
| 30 Jun flood | 1,490 | 1,083 | 193,114 | 34,277 |
| 12 Jul | 1,510 | 1,163 | 184,885 | 26,316 |
| 10 Sep wet control | 178 | 136 | 12,128 | 2,716 |
| 22 Sep dry control | 167 | 110 | 9,091 | 2,230 |

First demonstration: building `osm:way/316981819` (commercial, 1,324 m², lon 3.52682, lat 6.44100) lies 100% inside brightening on 30 Jun, 96% on 12 Jul, 0% on both controls. Proof: `buildings_overlapping.csv` rows, `demo_building.json`, `crops/*.svg`. The building's condition remains unknown: brightening at C-band in a city is consistent with water on the ground next to walls (double bounce) but can also come from construction, parked vehicles or moisture.

## B2 result (real data, run b2-*)
- **Building completeness:** OSM 11,920 vs Google Open Buildings v3 (confidence ≥ 0.75) 25,261 in the window: count ratio 0.47, area ratio 0.56. OSM counts are lower bounds.
- **Second building source:** flood day 2,774 Open Buildings overlap brightening (controls 441 / 362). Range across sources for the flood day: 1,490–2,774 buildings.
- **Population (WorldPop 2026 R2025A, modelled):** 9,800 of 116,217 modelled residents in the window live in cells overlapping flood-day brightening (cell-uniform assumption); controls 697 / 553. Not "people affected".
- **Nine rule settings (from source arrays, V1 labels reproduced bit-for-bit):** flood-day brightening 5.6%–16.2% of observed land (test side 5.3%–17.4%, same as evaluation/ASSESSMENT.md); OSM buildings overlapping 872–2,850.
- **One-cell (10 m) shift:** OSM buildings overlapping 1,490 → 1,507–1,519; road 33.5–34.8 km. Position errors of one cell change counts by ≤ 2%.
- **Terrain (Copernicus GLO-30 DSM, EGM2008):** flood-day share of land brightening falls from 10.3% (lowest fifth, < 1.8 m) to 8.2% (highest fifth, > 4.6 m); by slope from 10.3% (< 1°) to 2.4% (> 8°, 996 cells). Weak association on a surface model that includes roofs; no causal claim.
- **Facilities:** too few mapped schools/clinics in OSM to report; shown as unavailable.

## Resume
- Working tree: commit everything under `src/twin`, `scripts/twin.py`, `tests/twin_tests`, `docs/twin`. Local-only caches in `twin-work/cache/` (OSM, Open Buildings, WorldPop, DEM) are re-downloadable: see RUNBOOK.md.
- Last good runs: `a1-*`, `b1-*`, `b2-*` under `twin-work/runs/` (IDs change when code changes; the fingerprint is content-based).
- Next command: none required; the twin is complete on `twin/r1`. To rebuild: `scripts/twin.py web`, then `scripts/twin.py bundle`.
- Costs: $0. Downloads 2026-12-12: OSM 9.2 MB, Open Buildings 11.3 MB (Earth Engine, free tier), WorldPop 158 MB, DEM 28 MB.
- Risks: OSM/Open Buildings/WorldPop are not dated to June 2026; DSM is not bare earth; no drainage, gauge or stage data yet (C0).

## What Chibugo can say today
One verified result: on the flood morning about 9.8% of observed land on the east test half brightened on radar, 12× the control days, and 1,490–2,774 mapped buildings sit on that signal across two independent building maps. One limitation: radar brightening is not a confirmed flood, and the building maps post-date the event. Skill demonstrated: decisions on denominators and on using a second building source (AI-assisted implementation; see REPORT.md, "Who did what").
