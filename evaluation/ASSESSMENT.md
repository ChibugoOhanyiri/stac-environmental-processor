# M4 scientific assessment (2026-11-07; updated 2026-12-19)

**Route: qualitative assessment with controls and sensitivity** (DATA_AND_VALIDATION.md: "with only qualitative evidence, publish qualitative assessment and sensitivity analysis; do not invent precision/recall").

## 1. Reference audit (what outside evidence exists)
| Reference | What it can support | What it cannot support |
|---|---|---|
| News reports, 29 Jun–12 Jul 2026 (evidence/EVENT_EVIDENCE_2026.md) | Flooding happened in Lekki/VI on 30 Jun, same morning as the pass; named districts and roads | Where the water edge was; depth; timing at 06:29 |
| The user's first-hand account (stay at Orchid, 27 Jun–2 Jul) | Persistent flooding around Orchid in that week | A map; independent verification (author's own account) |
| NASA GPM IMERG V07 rainfall | Heavy rain before the 30 Jun pass (48 mm/48 h); which dates are wet/dry | Street-level rain (≈10 km grid); flooding itself |
| JRC Global Surface Water 1.4 | Where water normally is (1984–2021) | Flood-day water; water bodies created after 2021 |
| OpenStreetMap place positions | Approximate positions of named places | Flood extent |
**Conclusion:** no reference gives a flood boundary at the time of the pass. Therefore **no precision, recall, F1 or IoU is reported**, and none should be quoted.

## 2. What was tested instead
| Test | Result | Evidence |
|---|---|---|
| Comparison days (wet 10 Sep: similar 48 h rain total, no flood reports found; relatively dry 22 Sep) | Flood day ≈10% land louder vs <1%. These days also set the change threshold (row below), so they are not fully independent | M3_CONTROL_TEST, M3_LABELS |
| Threshold search (recorded 2026-12-19) | Smallest change threshold with both comparison days ≤ 1% of west-half land: 3.5 dB; dark water ≤ 1% of August land: −17 dB. Matches the committed rules | scripts/select_thresholds.py, evidence/m3_threshold_search_5km.csv |
| East test half (thresholds fixed on the west half; smoothing window chosen on the whole square, S29) | 9.84% vs 0.76–0.82% of observed land (9.4% vs 0.73–0.79% of all cells) | M3_LABELS, docs/twin/RESULTS.md |
| VV vs VH (2026-12-19; VH threshold 3.0 dB from the same practice rule) | East half: VV 9.84% (12×) vs VH 4.00% (4.8×); on 28 Oct VH 3.73%, nearly the flood level | scripts/polarisation_check.py, evidence/polarisation_vv_vh_5km.csv |
| Persistence (next heavy rain, 12 Jul) | 42.6% of test-side red repeats vs 9.2% of all test land red on 12 Jul (4.6×). 9.2% is a marginal rate, not a true chance level: radar cells are spatially correlated | M3_PERSISTENCE_AND_REFERENCE |
| Different "normal" (January, twin S1A; before the flood, unlike the after-event August baseline) | 17.2% vs 2.4%; 81% overlap with August result | M3_PERSISTENCE_AND_REFERENCE |
| Named places (OSM, 250 m) | All 5 higher than both comparison days; only 2 of 5 above their half's average (Chevron Drive, and the author's own Orchid point, which is not independent) | M3_SUMMARY, m3_point_checks_5km.csv |
| **Sensitivity (this milestone)**: windows 3/5/7 px × change 3.0/3.5/4.0 dB, test side | Flood/control ratio **6×–15×** in all 9 combinations; flood-day land louder **5.3%–17.4%** | evidence/m4_sensitivity_5km.csv (scripts/sensitivity.py) |

## 3. The defensible claim
> On 30 June 2026 at 06:29 (Sentinel-1D), about 9.4% of observed land (range 5–17% depending on reasonable rule choices) in a 5 × 5 km study area of central Lekki showed radar brightening, 6–15 times the rate on a wet comparison day (similar 48-hour rain total) and a relatively dry comparison day processed the same way. The pattern held on the east test half (partly held out: the smoothing window was chosen on the whole square), repeated in the next heavy rain and held against a dry-season baseline recorded before the flood. This is **measured surface change consistent with the reported urban flooding** (PRD level 2). It is **not** a validated flood-extent map, and it does not identify individual flooded streets.

## 4. Uncertainty statement
- **Robust:** that a strong, unusual brightening occurred on flood morning (all 9 rule combinations, two baselines, east test half that was partly held out).
- **Uncertain:** how much area (factor ~3 across rule choices) and exactly where (point checks weak).
- **Unknown:** depth, duration within the day, water under dense trees or in narrow streets erased by smoothing.

**What would have falsified it:** the wet comparison day brightening as much as the flood morning; the east half not holding the pattern; the January baseline removing it; VV and VH giving the same weak contrast; brightened spots not repeating on 12 July. None happened.

**Physical interpretation:** what is measured is a backscatter increase. Double bounce between water and building walls is one possible cause, not an observed one; it depends on building orientation, and layover and shadow in built-up areas can hide or displace signal. Construction, vehicles and wet surfaces can also brighten.

## 5. Failure cases (kept, not hidden)
1. **Dark-water rule nearly useless here:** −17 dB catches only 33% of known water (wind on the lagoon); new dark water ≈0%.
2. **Lagoon is noisy on dry days** (17.5% louder on the dry comparison day): handled by the "always water" label (historically frequent water, JRC occurrence over 50%).
3. **Dark sand strip** at the south edge: dark on all dates, not JRC water; correctly "no change", but shows dark ≠ water.
4. **Agungi** (named in news): only 2.6% red within 250 m, below the area average.
5. **Location ambiguity:** the M1 "Orchid" point is 1.5 km from OSM's Orchid Road midpoint.
6. **Unexplained compact red block** (practice side, fig11/fig15): possibly construction; not interpreted.
