# Results

One row per verified finding, including negative and null results. Run IDs are content fingerprints (same inputs give the same ID). Runs as of 2026-12-14: A1 `a1-3da557d0b205`, B1 `b1-182973dd230a`, B2 `b2-9864b73664ff`, C2 export `c2-9665defc983f`, D1 observation history `d1-508161580e90`, D2 review `d2-f1ab6092b309`. Commands: ARCHITECTURE.md and RUNBOOK.md.

## Radar brightening (A1, observed)
| Finding | Value | Denominator | Range / check | Run |
|---|---|---|---|---|
| Flood morning, east test half | **9.84%** brightened | 113,610 observed land cells | 9 rule settings 5.3–17.4% | a1, b2 |
| Flood morning, whole square | 9.42% | 220,722 observed land cells | 9 settings 5.6–16.2% | a1, b2 |
| Next heavy rain (12 Jul), east half | 9.22% | 113,610 | | a1 |
| Wet control (10 Sep), east half | 0.76% | 113,610 | | a1 |
| Dry control (22 Sep), east half | 0.82% | 113,610 | | a1 |
| Flood morning vs controls under every rule setting | flood ≥ 5× the higher control | same land cells | lowest ratio 16.2% vs 3.0% (3 px, 3.0 dB) | b2 |
| Same share ÷ all cells (V1 convention) | 8.31% | 250,000 cells | includes water, which cannot brighten | a1 |

## Exposure (B1, B2, observed)
| Finding | Flood morning | Wet control | Dry control | Notes | Run |
|---|---|---|---|---|---|
| OSM buildings overlapping brightening | **1,490** of 11,920 | 178 | 167 | 1-cell shift: 1,507–1,519 (≤ 2%) | b1, b2 |
| … with ≥ 25% of footprint | 1,083 | 136 | 110 | | b1 |
| Open Buildings overlapping | **2,774** of 25,261 | 441 | 362 | second, independent map | b2 |
| OSM buildings, 9 rule settings | 872–2,850 | | | | b2 |
| Vehicle road under brightening | 34.3 km of 341 km | 2.7 km | 2.2 km | bridges and tunnels excluded | b1 |
| Modelled residents in overlapping 100 m cells | ~9,800 of 116,217 | ~700 | ~550 | WorldPop projection; not "affected" | b2 |
| OSM completeness vs Open Buildings | count ratio 0.47, area ratio 0.56 | | | OSM counts are a floor | b2 |
| Demonstration building (OSM way 316981819, commercial, 1,324 m²) | 100% of footprint on signal | 0% | 0% | 96% on 12 Jul | b1 |

## Terrain (B2, observed; weak association)
| Finding | Value | Notes |
|---|---|---|
| Brightening share by surface height, lowest fifth (< 1.8 m) vs highest fifth (> 4.6 m) | 10.3% vs 8.2% | surface model includes roofs; no causal claim |
| By slope, < 1° vs > 8° | 10.3% vs 2.4% | > 8° bin has only 996 cells |

## Rain (C1, observed estimate)
| Finding | Value | Notes |
|---|---|---|
| Rain 48 h before the 06:29 WAT pass | 48.2 mm | IMERG area mean; matches the V1 figure of 48 mm |
| 24 h / 6 h before | 5.6 mm / 1.0 mm | |
| Heaviest half hour | 7.2 mm/h starting 09:00 WAT | **after** the radar picture |
| Whole series, 28 Jun 00:00 – 1 Jul 06:00 UTC | 89.2 mm, 156 half-hours, no gaps | |

## Solver checks (C1, synthetic)
10 of 10 pass: dry stays dry; closed flat basin stores 720.0 m³ = hand calculation; sloped basin drains with budget residual < 1%; grid ×2 and CFL 0.9 → 0.5 change outflow by < 0.1%; downstream level rise holds back more water. Evidence: docs/twin/evidence/c1_solver_checks.json.

## Hypothetical scenarios (C2, hypothetical; not the event)
100 mm evenly over 6 hours unless stated; surface model includes roofs; no drains; no infiltration.
| Scenario | Grid | Land with ≥ 10 cm at peak | Deepest cell | Out to edge | Budget residual |
|---|---|---|---|---|---|
| S1, edge level 0 m | 50 m | 23.2% | 1.25 m | 0.54 Mm³ of 2.50 | 0 |
| S2, edge level +0.5 m | 50 m | 24.2% | 1.25 m | 0.51 Mm³ | 0 |
| S1, rougher ground (n 0.05) | 50 m | 23.8% | 1.26 m | 0.49 Mm³ | 0 |
| S1, half the rain (50 mm) | 50 m | 15.8% | 1.00 m | 0.16 Mm³ of 1.25 | 0 |
| S1 | 100 m | 21.1% | 1.17 m | 0.72 Mm³ | 0 |
| S1 | 20 m | 24.6% | 1.54 m | 0.45 Mm³ | 0 |

- **Resolution dependence (reported as the kit requires):** the wet share rises 21.1 → 23.2 → 24.6% as cells shrink 100 → 50 → 20 m, and the deepest cell rises 1.17 → 1.54 m. Broad patterns are stable; point depths are not.
- **Rain amount matters most:** halving the rain drops the wet share by about a third; roughness and edge level move it by under 1.5 points.

## Negative finding: model wet areas do not explain the radar signal (C2)
For S1 at 50 m: 26.6% of brightened land cells lie in model-wet cells, and 10.8% of model-wet land cells are brightened, against 9.4% of all observed land. Agreement is barely above chance, under every variant (9.8–10.9%). Likely reasons: the surface model includes roofs, the model has no drains, and radar brightening comes from walls standing in water rather than from open water depth. This is **not** a validation test in either direction (the model is hypothetical and the radar layer is not a water map).

## Refresh (D1, observed metadata)
| Cycle | Candidates | Outcome | State |
|---|---|---|---|
| 1 (saved CDSE search of 27 Sep) | 13 | 10 incompatible, 2 revised (CDSE vs Earth Engine product versions of 30 Jun and 12 Jul), 1 late (18 Jun) | d1-15fac969b246 |
| 2 (live CDSE search 2026-12-13, 23 Sep – 13 Dec) | 19 | **6 new Sentinel-1D track-95 scenes, 4 Oct – 3 Dec 2026**; 13 incompatible (Sentinel-1C or ascending) | d1-1a1de595fbca (previous kept) |
| Repeat of either | same | same state reused, nothing duplicated | |
After cycle 2 the history was correctly marked **stale** (newest processed observation 22 Sep, 82 days old).

**Processed newer scene (3 Dec 2026, D1 run d1-62c1bc21a6dc).** The 3 Dec Sentinel-1D scene was preprocessed through Earth Engine (same recipe, same 10 m grid as V1, 250,000 valid pixels) and labelled with the unchanged V1 rules. Radar brightening: **0.98% of the east test half, 1.01% of the whole area**; 440 OpenStreetMap and 526 Open Buildings footprints touch the signal (as mapped; 308 of the 440 OSM ones are not confirmed by the 2026 presence checks, against 143 of 1,490 on the flood morning, so this count is inflated by beach footprints); 2.1 km of road. No flood was reported that morning, and the value sits with the two controls (about 1%), far below the flood morning (9.84% east). This is a fifth independent check, not a validation. The history is now **fresh** (10.4 days). The other five new scenes were then processed the same way:

| Pass (06:29 WAT) | D1 run | East test half | Whole area | Rain 48 h before (IMERG) |
|---|---|---|---|---|
| 30 Jun (flood) | V1 | 9.84% | 9.42% | 48 mm |
| 10 Sep (wet control) | V1 | — | 0.86% | — |
| 22 Sep (dry control) | V1 | — | 0.71% | — |
| 4 Oct | d1-1a9e29bf89fc | 0.58% | 0.47% | 0.6 mm |
| 16 Oct | d1-827e3f7e0165 | 0.95% | 1.02% | 5.0 mm |
| 28 Oct | d1-ec311f3d0511 | 4.11% | 4.21% | 14.8 mm |
| 9 Nov | d1-781c965eb97d | 0.79% | 0.82% | 0.0 mm |
| 21 Nov | d1-508161580e90 | 0.79% | 0.76% | 1.0 mm |
| 3 Dec | d1-62c1bc21a6dc | 0.98% | 1.01% | 3.0 mm |

Whole-area shares use observed land as the denominator. Seven of the eight ordinary passes sit at or below about 1%. 28 Oct is the exception: about 4x the controls after moderate rain, still well under half the flood morning. It is in the review queue (deferred) and is not called a flood.

## Building map check against radar and Dynamic World (T11, T12)
Footprints whose brightest touched cell in the August 2026 VV median is below -10 dB (open ground median -10.9 dB): OSM 1,098 of 11,920; Open Buildings gap-fill 2,000 of 14,850; mostly in the coastal strip south of 6.430 N (OSM 967 of 2,326 there). Of the 1,490 OSM buildings on the 30 June signal, 107 are flagged. Not drawn in 3D; counts unchanged.

T12 adds Dynamic World (highest touched mean "built" probability, dry season 2025–26, at least 0.3) as a second check; a footprint is drawn only if both agree. Not confirmed: OSM 1,465 of 11,920 (143 on the 30 June signal); Open Buildings 2,817 of 14,850 (229 on the signal). Median highest "built" value: 0.60 for town footprints, 0.21 on the beach strip.

### Hand check of 200 footprints (T14)
Chibugo labelled all 200 sampled footprints by eye on Esri imagery (14 Dec 2026, blind to the check's answer, no "can't tell"). Labels: docs/twin/building_check/labels_chibugo_2026-12-14.csv.

| Group (50 each) | Labelled a real building |
|---|---|
| Coast, drawn in 3D | 44 of 50 (88%) |
| Town, drawn in 3D | 46 of 50 (92%) |
| Coast, hidden | 26 of 50 (52%) |
| Town, hidden | 29 of 50 (58%) |

Weighted to the whole map (22,488 drawn; 4,282 hidden): about **92% of drawn footprints are real** (each group of 50 has a margin of roughly ±8 to ±14 points), and about **half of the hidden ones (roughly 2,300) are real too**, mostly beach settlements. So the check is good at keeping fake boxes out, but too strict: it also hides many real buildings.

## Review queue (D2)
Run d2-f1ab6092b309: 5 items, 4 closed, 1 open (28 Oct, deferred). The decisions were entered by Claude (AI) on Chibugo's behalf and are labelled that way in docs/twin/review/feedback.csv; they are not an independent human review. The hypothetical model runs stay valid because the terrain file is unchanged.

## Not found / not possible
- No independent observation of flood extent or depth exists for this morning: no accuracy can be computed.
- Schools and clinics are too sparsely mapped to report.
- SWMM (drain model) could not run on this Mac (process killed on load), and no drain data exist to feed it.
