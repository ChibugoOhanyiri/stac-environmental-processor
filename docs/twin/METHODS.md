# Methods: Lekki flood twin (R1 with hypothetical model work)

Written 2026-12-13. Every number here comes from a recorded run; see RESULTS.md for run IDs.

## Question
On the morning of the reported Lagos flood (30 June 2026), what did satellite radar measure over a 5 km square of Lekki, what mapped buildings, roads and modelled residents sat on that signal, and how does that compare with quiet control days? A second, separate question: under a named, made-up storm, where would water tend to collect on today's ground surface, and how sensitive is that answer to the assumptions?

## Study area and model domain
- **Study area:** the V1 square: 5 km × 5 km, EPSG:32631 (UTM zone 31N), 500 × 500 cells of 10 m, origin x 557,210 m, y 714,930 m (top-left). Longitude 3.517–3.563 E, latitude 6.422–6.468 N.
- **Practice/test split (from V1, decision S25):** the west half was used to tune the rules; the east half was checked once. 25 cells (250 m) of gap between them.
- **Model domain (C2):** the same square at 50 m cells (100 × 100), plus a 100 m and a 20 m version for the grid check. The edges of the square are treated as open water at an assumed level. Water from outside the square is not included (the real catchment is unknown, MODEL-GATE.md).

## Sensor, passes and comparison dates
- Sentinel-1D C-band radar, descending track (relative orbit) 95, VV and VH polarisation, 06:29 WAT (05:29 UTC) on every date. Processing: Google Earth Engine `COPERNICUS/S1_GRD` (calibrated, terrain-corrected), as in V1.
- Dates: 30 June 2026 (flood morning), 12 July 2026 (next heavy rain), 10 September (wet control), 22 September (dry control).
- Reference: median of the August 2026 passes on the same track. For the June and July mornings this reference comes **after** the date, so it is a retrospective comparison (labelled in every output; `src/twin/timeutil.check_reference_window`).

## Labels (V1, unchanged)
Per 10 m cell: 0 no change, 1 persistent water, 2 new dark water, 3 radar brightening ("land got louder": smoothed VV rose by at least 3.5 dB over the reference), 4 can't tell, 255 not observed. Rules: 5 × 5 smoothing, 3.5 dB change, −17 dB water threshold (V1 decision S26).

## Denominators (A1)
Every share names its denominator:
- **all cells** (250,000; the V1 viewer convention, includes water);
- **observed** (label ≠ 255);
- **observed land** = observed and JRC Global Surface Water occurrence = 0 (never water in 38 years). Radar brightening can only be assigned on land, so "share of land" divides by observed land (220,722 cells in the whole square; 113,610 on the east test half).

## Ground sources (B1, B2)
| Layer | Source and date | Use |
|---|---|---|
| Buildings | OpenStreetMap via Overpass, extract 2026-12-12 (ODbL) | Footprint overlap with brightening |
| Buildings, second map | Google Open Buildings v3, confidence ≥ 0.75 (CC BY 4.0), via Earth Engine | Completeness check; second count; viewer gap-fill |
| Roads | OSM `highway` classes for vehicles; bridges and tunnels reported separately | Length under brightening |
| Population | WorldPop Global2 R2025A, 2026 constrained, 100 m (CC BY 4.0) | Modelled residents in overlapping cells |
| Terrain | Copernicus DEM GLO-30 (surface model, EGM2008 heights) from AWS Open Data | Terrain/slope bins; model ground |
| Rain | NASA GPM IMERG V07, half-hourly, area mean over the square | Rain timing; screening volumes |

All building and road layers post-date the event; they describe today's city.

## Exposure formulas (B1)
- Footprint overlap (m²) = area(building ∩ brightening polygon) in EPSG:32631, inside the square. A building "overlaps" if overlap > 0; a stricter count uses ≥ 25% of its footprint. Overlap fraction is capped at 1.
- Road length under the signal = length(road ∩ brightening), excluding bridges and tunnels (radar sees the deck).
- Population = sum over WorldPop cells of (cell population × share of the cell inside brightening), assuming people are spread evenly within each 100 m cell. Reported as "modelled residents", never "people affected".
- Hand-checked example (kit oracle): two buildings, 54 m² overlap; a 20 m road segment; 200 m² of signal (tests/twin_tests/test_b1_exposure.py).

## Sensitivity and position checks (B2)
- Nine rule settings: smoothing 3, 5 or 7 cells × change threshold 3.0, 3.5 or 4.0 dB, relabelled from the original radar arrays. The V1 setting reproduces the published labels bit for bit before any other setting is used.
- Position: the brightening layer shifted one cell (10 m) north, south, east and west.

## Rain conversion (C1)
Interval depth (mm) = intensity (mm/h) × duration (h). Gross volume (m³) = depth (mm) × area (m²) / 1000. Example: 10 mm/h for 30 minutes = 5 mm; over 1 km² = 5,000 m³. A screening runoff volume = gross volume × a runoff coefficient between 0 and 1, which must cite its source (none is applied in this release). Series rules: UTC times ending in Z, no duplicate or overlapping intervals, no negative values, and gaps reported rather than filled (`src/twin/forcing.py`).

## Solver (C1, C2)
- ANUGA 4.2.0, a 2D shallow-water solver (finite volumes on triangles), in a separate environment (`.venv-model`). Rain is added with a rate operator; the square's edges have a fixed water level.
- Synthetic checks before any Lekki run: dry basin stays dry; closed flat basin stores exactly the rain (720 m³, checked by hand); a sloped basin drains; a downstream level rise holds water back; doubling the grid and halving the time step change outflow by under 0.1% (docs/twin/evidence/c1_solver_checks.json).
- Hypothetical scenarios (C2): S1 = 100 mm spread evenly over 6 hours, edge water level 0 m (EGM2008), Manning roughness 0.03, no infiltration, no drains, 2 hours after rain. S2 = S1 with the edge level 0.5 m higher. Variants: roughness 0.05, half the rain, 100 m and 20 m grids.
- Water budget per run: initial storage + rain + net boundary flow − final storage = residual; the run fails if |residual| ≥ 1% of supply. The sloped-case budgets use ANUGA's own record of water crossing the edge, so they check the solver against itself; the flat closed basin is the independent check.
- Model versus radar: for each scenario, observed-land cells are split into four groups (both wet in the model at ≥ 10 cm and bright on radar; radar only; model only; neither). This describes agreement; it is **not** validation, because the radar signal is not a water map and the model is hypothetical.

## Refresh (D1)
New radar scenes are accepted only if they match V1 (Sentinel-1D, descending, track 95, VV+VH, footprint covering the square). Scene identity is the product ID without its final 4-character version code. Duplicates are skipped, revised versions flagged for review, late arrivals flagged, and the history is stored as a verified run so a failed update keeps the last good state (`src/twin/refresh.py`, decision T07).

## Uncertainty
Reported as ranges from the rule-setting and position checks and from the model's assumption variants. There is no statistical confidence interval: no independent observations exist to estimate one.

## Independent evaluation plan (not done; needs data)
Timed depth marks or geotagged photos with known heights at 10 or more sites, some held out; a lagoon water-level series for 28 June – 1 July 2026; and drain geometry for one drainage unit. Metrics would be registered before looking: bias and mean absolute error for depth; for extent, precision and recall only where reliable wet and dry labels cover the area. Requests drafted in ACQUISITION-REQUESTS.md (not sent).
