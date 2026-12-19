# Limitations

What this work cannot tell you, and why. Each point names the effect on the results.

## Timing
- **One picture, one moment.** The radar passed at 06:29 WAT. The heaviest half hour of rain that morning (7.2 mm/h in the IMERG estimate) came at 09:00 WAT, after the picture, and news reports describe the worst flooding later in the morning. The radar may have seen the city before its peak.
- **Retrospective reference.** The "before" picture is an August 2026 median, which comes after the June and July dates. The comparison describes change relative to a later dry period. It cannot be used to forecast.

## Reading radar over a city
- **Brightening is not a water map.** In a city, C-band radar brightens when water lies next to walls (the "double bounce" between flat water and a vertical wall), but also with new construction, parked vehicles, scaffolding, wet roofs and changes in how the wind ruffles water. Two control days at under 1% show that the flood-morning signal is unusual, not what caused it.
- **Open water in streets can look dark, not bright**, and the V1 dark-water label is weak here (it catches only a third of known permanent water). Flooded open ground may be missed.
- **Smoothing.** Labels are smoothed over 5 × 5 cells (50 m). Narrow features, such as a single flooded street, can disappear or spread.
- **Weather.** Radar sees through cloud, but heavy rain at the moment of the pass and wind on open water can change the signal.

## Ground layers
- **Buildings and roads are from 2026-12, not June 2026.** Buildings built or demolished in between are wrong for the event.
- **OpenStreetMap is incomplete here:** it holds about 47% as many buildings as Google Open Buildings in the square. OSM counts are a floor. Open Buildings is an AI detection from older imagery and has its own errors.
- **Building heights in the 3D view are guesses** (3 m per mapped floor, else 6 m). They are for display only and are used in no calculation.
- **Population is modelled.** WorldPop 2026 is a projection spread evenly within 100 m cells. "Residents in overlapping cells" is not "people affected".
- **Schools and clinics** are too sparsely mapped in OSM to report.

## Terrain and water
- **Coarse surface model.** Copernicus GLO-30 is a 30 m *surface* model: it includes roofs and trees, and its stated vertical error is up to 4 m. Street flood depths are around 0.1–1 m, so the terrain error is larger than the depths in question.
- **Tides and lagoon level unknown.** No public water-level series for Lagos Lagoon in June 2026 was found. The model's edge level is an assumption.
- **Drains unknown.** No drain map, sizes or invert levels; informal and blocked drains are common. The model has no drains and no soaking into soil, so it over-states standing water in the way a worst case does.
- **Catchment unknown.** Water flowing into the square from outside it is not represented.

## The hypothetical model
- It is a what-if on today's surface, not a reconstruction. Its wet areas barely match the radar signal (about 11% of model-wet land had radar brightening, against 9.4% across all land), which is expected given the roof-including surface and the different physics of the two signals.
- Changing roughness, lagoon level and grid size moves the wet share by a few percentage points; halving the rain changes it most.

## Calibration and evaluation
- **Nothing is calibrated** against observed depths or extents, and no accuracy is claimed. Agreement between model and radar is not validation.
- The twin is an **experimental prototype** under the kit's own definition until an independent comparison with held-out observations exists.

## Building footprints may not exist on the event date (T11, T12)
OSM and Open Buildings were made from imagery of other dates. A radar presence check (August 2026 Sentinel-1 VV) finds no sign of a structure under 1,098 OSM and 2,000 Open Buildings footprints, mostly on the beach. The viewer no longer draws these as 3D buildings, but the exposure counts still use the maps as mapped (107 of the 1,490 OSM buildings on the 30 June signal are flagged). The check is evidence, not ground truth: small shacks can be missed and a few footprints on bare sand pass.

Since T12 a second check from Dynamic World (dry season 2025–26, "built" probability at least 0.3) must also agree. With both checks, 1,465 OSM and 2,817 Open Buildings footprints are not drawn in 3D (143 and 229 of them on the 30 June signal). Both checks are satellite evidence of different kinds; neither is a site visit. A blind hand check of 200 footprints (T14) found about 92% of the drawn ones are real, but about half of the hidden ones are real too (roughly 2,300 buildings, mostly on the beach). Hidden footprints are therefore shown as flat outlines, not removed. One labeller, imagery of unknown date.

## Gaps that will stay open (T13)
- **No event replay (C3) and no independent evaluation (D3).** No timed water depths, flood outlines, drain plans, lagoon levels or bare-earth terrain are public for this morning, and no data requests were sent. Nothing in this project is validated against observations of the flood.
- **Ordinary days are few.** Eight ordinary passes (two September controls and six passes from 4 Oct to 3 Dec) give a background of about 0.5–1.0% brightening, except 28 Oct (4.1% after 14.8 mm of rain). That is a small sample, all after the flood and mostly in the dry season.
- **The demo video is a screen recording** of the same viewer; it adds no evidence.

## Found in the code review of 14 Dec 2026 (fixed or accepted)
Fixed: the test-half wording (S29); public export safety checks; the hypothetical flood map no longer paints permanent water as flooded land; rain totals with missing half-hours are shown as not available; tiny building overlaps no longer round to zero (143, not 142, unconfirmed buildings on the 30 June signal); unconfirmed footprints stay visible as flat outlines in the 2D view and at Height above 1x; a shared link with a bad hour no longer blanks the map; credits now include Dynamic World and the full Esri imagery credit; a badly formatted scene time is rejected instead of crashing the refresh.
Accepted, not fixed:
- JRC "no data" pixels are treated as never-water land (src/preprocess.py fills masked occurrence with 0). The Lekki occurrence layer has no gaps, so no result changes, but other areas would need this fixed.
- Some V1 checks (scripts/sensitivity.py, point_checks.py) divide by land including unobserved cells. The Lekki scenes have no unobserved cells, so the numbers are unchanged.
- The model's water mask uses JRC occurrence of 50% or more; the V1 labels use more than 50%. Re-running the model for this edge case was not worth it.
- The review queue reads the latest viewer export; run `scripts/twin.py web` before `scripts/twin.py review`.
- Rolling back the observation history goes back one step only.
- The rule search for the two thresholds (S26) has no committed script; it was re-derived by hand and matches.
- No automatic test covers the building presence rule as wired into `scripts/twin.py web`, or the 48-hour rain window.
