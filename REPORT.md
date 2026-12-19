# Did the satellite see the Lagos flood? Radar evidence from Lekki, 30 June 2026

*Project report, version 1.1 (19 December 2026; first version 7 November 2026). Written in plain English; technical terms are explained where they first appear. Version 1.1 tightens the wording and adds checks; the changes are listed at the end.*

## The question
Heavy rain flooded parts of Lagos at the end of June 2026. News outlets named Lekki and Victoria Island, and a Lagos State commissioner called the rainfall of Tuesday 30 June an extreme event. I was staying at Orchid, Lekki, that week and saw the flooding myself.

People who respond to floods, plan cities or assess damage need more than "it flooded". They need to know where the ground changed, how sure we can be, and whether someone else can check the work. Radar satellites pass over Lagos every few days, through cloud. The research question is deliberately narrow:

**Did the Sentinel-1 radar pass on the morning of 30 June 2026 record surface change over a 5 × 5 km study area of central Lekki (25 km²) that stands out from comparison days processed the same way, and can that change be packaged as evidence someone else can check?**

It does not ask where the flood water was, how deep it was, or which streets flooded. Those need ground truth this project does not have.

## The data
- **Sentinel-1 radar** (European Space Agency, free). Radar sends its own microwave pulse and listens for the echo (*backscatter*, measured in decibels, dB), so it sees through cloud and works at night. Sentinel-1D passed over Lekki at **06:29 on 30 June 2026**, the flood morning. Each picture has two channels: **VV** (sent and received vertically) and **VH** (sent vertically, received horizontally). The main result uses VV; VH is compared below.
- **Baseline pictures:** the same satellite on the same path in August 2026 (5, 17 and 29 August, combined as a median). August is *after* the flood, so this is a retrospective design (looking back at an event already known to have happened). A January 2026 dry-season baseline from Sentinel-1A, recorded *before* the flood, is used as a check.
- **Comparison days:** 10 September (wet comparison: 49 mm of rain in the 48 hours before the pass, similar to the flood day's 48 mm; no flood reports found) and 22 September (relatively dry comparison: 2.7 mm). A similar 48-hour total does not make the two days equally rainy in timing or intensity.
- **Rainfall:** NASA's satellite rain estimate (GPM IMERG V07), averaged over the square.
- **Historically frequent water:** the JRC Global Surface Water map (1984–2021). Cells where JRC saw water more than half the time are labelled "always water" in the code; in plain terms that means *historically frequent water (occurrence over 50%)*.
- **Place names:** news reports, positioned with OpenStreetMap.
- **Optical pictures were considered and rejected:** Sentinel-2 tiles nearest the flood were 91.55% cloud (28 June) and 89.17% cloud (3 July), so radar was the only usable satellite view.

**Who does what.** Google Earth Engine (free noncommercial tier) selects the scenes, applies its standard Sentinel-1 GRD preparation (calibration, thermal-noise removal and terrain correction to a 10 m grid), builds the August median and exports two aligned pictures. Local Python does everything after that: smoothing, labels, the practice/test split, the threshold search, sensitivity checks, the STAC catalogue and the maps. **Total cost: $0.**

## What I did, step by step
1. **Checked that the satellite actually saw the event** (milestone 1). Found the 30 June pass, checked its timing against dated news reports and exported a first sample.
2. **Made the processing repeatable** (milestone 2). One command takes a small settings file (place, dates, satellite) and produces two aligned pictures plus a *receipt*: the picture IDs, software versions, file fingerprints (SHA-256) and Earth Engine's step-by-step recipe. Five runs on two computers, and later a fresh install from GitHub, gave **byte-identical** files.
3. **Read the pictures** (milestone 3), on the 5 × 5 km square:
   - **Smoothing:** radar pictures are grainy (*speckle*). Each pixel was averaged with its 5 × 5 neighbours (50 m), in real power units, not dB. This window was chosen by looking at the whole square, flood day included.
   - **Practice and test halves:** the square was split into a west practice half and an east test half with a 250 m gap. The two threshold numbers were chosen on the west half only.
   - **Threshold search (recorded):** [scripts/select_thresholds.py](scripts/select_thresholds.py) tries every change threshold from 2.0 to 6.0 dB and keeps the smallest one at which *both comparison days* flag at most 1% of west-half land. Result: **3.5 dB** (wet comparison 0.96%, dry 0.55%; 3.0 dB fails at 1.56%). For dark water it keeps the highest whole dB with at most 1% of August land below it: **−17 dB**. Both match the numbers committed in November ([evidence/m3_threshold_search_5km.csv](evidence/m3_threshold_search_5km.csv)). The comparison days therefore helped set the threshold; they are not fully independent checks of it.
   - **Labels:** every pixel got one label: *land got louder*, *always water* (historically frequent water), *new dark water*, *can't tell*, *no change* or *not observed*.
4. **Tested how sure we can be** (milestone 4): nine rule settings, the January baseline, the next heavy rain (12 July), VV against VH, and checks at named places.
5. **Published the results in a standard format** (milestone 5): a STAC catalogue (the "library cards" of the satellite world) with the label maps and the backscatter pictures, validated against the official schemas and searchable through a local STAC API.
6. **Built a clickable map** (milestone 6) and **release checks** (milestone 7).

## What we found
**1. The flood morning stands out clearly from the comparison days.**

| Comparison with August (east test half) | Share of observed east-half land that got much louder (VV, > 3.5 dB) |
|---|---|
| **30 June, flood morning** | **9.84%** (about 1.1 km²) |
| 10 September, wet comparison | 0.76% |
| 22 September, relatively dry comparison | 0.82% |

Over the whole square the flood-morning figure is 9.42% of observed land (20,781 cells, about 2.1 km²). The V1 map shows 8.31%, because it divides by all 250,000 cells including water; the area is the same.

**2. The signal is brightening, not darkening.** Calm open water normally looks *dark* to radar, but almost no new dark water appeared (under 0.01%). What was measured is an increase in backscatter. One possible explanation is *double bounce*: in a city, water in a street can bounce the pulse off building walls and back to the satellite, so flooded streets can look brighter. This project did not observe double bounce directly. How strong it is depends on how buildings face the satellite, and radar geometry in built-up areas (*layover*, where tall objects lean toward the satellite, and *shadow*, where they hide the ground behind them) can hide or move the signal. Brightening also has non-flood causes (below).

**3. VV and VH behave differently.** VH got its own threshold from the same practice-half rule (3.0 dB). On the east half, VV gave 9.84% on the flood morning (12 times the higher comparison day) while VH gave 4.00% (4.8 times). On 28 October, VH reached 3.73%, almost as high as on the flood morning, while VV reached 4.11%. The flood-morning contrast is much stronger in VV, which fits (but does not prove) a double-bounce explanation; the 28 October VH result suggests a different kind of surface change on that day ([evidence/polarisation_vv_vh_5km.csv](evidence/polarisation_vv_vh_5km.csv)).

**4. It survives the obvious objections, within limits.**
- *"It's just speckle."* Smoothing brought both comparison days below 1% of land while the flood morning kept about 10%.
- *"It's just rain."* The wet comparison day, with a similar 48-hour rain total, showed about one-twelfth as much. That rules out "any 48 mm of rain does this" in this square; it does not rule out that the timing or intensity of rain on 30 June mattered.
- *"You tuned the rules to fit."* Partly answered. The thresholds were set by the recorded search on the west half, using the comparison days, and held on the east half. The smoothing window was chosen by looking at the whole area; under every window tried (3, 5, 7 pixels) the flood morning stays 6–15 times the comparison days on the east half.
- *"August was a strange month."* Against the January dry-season baseline, the flood morning was 17% and a dry day 2.4%, and 81% of the brightened spots matched.
- *"Different rule numbers would change everything."* The size of the area depends on the rules (5%–17%), but under all nine settings the flood morning was 6 to 15 times the comparison days.

**5. The same spots light up again.** On 12 July, after even heavier rain (84 mm), 42.6% of the flood-morning bright spots on the test half lit up again. Across all east-half land, 9.2% lit up on 12 July, so the overlap is 4.6 times that rate. That 9.2% is only a rough baseline, not a true chance level: neighbouring radar cells are correlated (bright patches come in clumps), so overlaps are expected to be higher than that even without a shared cause. It is consistent with flood-prone streets but not proof of them.

## What we cannot say
- **This is not a flood map.** No source gives the water's edge at 06:29, so no accuracy figures (such as precision or recall) can honestly be calculated, and none are claimed.
- **It does not identify individual flooded streets.** At five places named in news reports or by me, the flood morning was higher than both comparison days at all five, but only two were above their half's average (Chevron Drive 15.5% and my own Orchid point 13.3%); the others (Orchid Road 5.1%, Victoria Garden City 7.9%, Agungi 2.6%) were below it. One of the two is my own location, so it is not an independent check.
- **Brightening has other causes**, such as construction, parked vehicles and wet surfaces. Comparison days reduce these but cannot rule them out.
- **50 m smoothing can erase narrow flooded streets.**
- **One satellite pass**, at 06:29. The rain continued until about 14:00.

**What would have shown this wrong:** if the wet comparison day had brightened as much as the flood morning; if the east half had not held the pattern; if the January baseline had removed it; if VH and VV had given the same weak contrast; or if the brightened spots had been scattered at random rather than repeating on 12 July. None of these happened, which is why the claim stands at "measured surface change consistent with the reported flood" and no higher.

**The defensible claim:** *on the morning of 30 June 2026, about 9.4% of observed land in a 5 × 5 km study area of central Lekki (9.8% on the east test half; 5–17% depending on reasonable rule choices) showed radar brightening 6–15 times the rate of a wet and a relatively dry comparison day processed the same way. That is measured surface change consistent with the reported urban flooding, not a validated flood-extent map.*

## Mistakes and what they taught
- An early search for May returned nothing and drew a broken map. The code now stops loudly on empty searches.
- A receipt once named a code version that did not contain the code that actually ran. Receipts now flag unsaved code.
- I typed an impossible date (31 June). Earth Engine refused it, and the settings check now catches it before going online.
- The textbook "dark = water" rule failed in Lekki. Rather than force it, the project reports brightening and states the limits.
- Earlier versions said the test half was fully held out and called the September day "equally rainy". Version 1.1 corrects both; see the list below.

## Who did what
I chose the case, supplied the first-hand flood account, created the accounts, ran the first seven Earth Engine scripts in the Code Editor, exported the first sample, and made the scope decisions: widening to 5 km, growing the area in steps, and the persistence check, which was my idea. For the twin extension I made the scope decisions recorded as T13 and T14, hand-labelled the 200-footprint building audit, and asked for a full second-opinion review of the work. **The Python code, analyses and write-ups were produced with an AI assistant (Claude, Anthropic)**, working with me in guided sessions. I directed the work and reviewed each step. The assistant wrote and ran the code. Every number in this report comes from files in the repository.

## Reproduce it
See the README, which separates three levels: inspect the committed results offline; rerun from the cached aligned pictures with Python only; or acquire the pictures again through a free Earth Engine noncommercial project. Every result above has a script, a receipt and an evidence file (`evidence/`, `evaluation/ASSESSMENT.md`).

## Next steps (planned, not done)
- Extend to the Lekki–Victoria Island corridor, which covers all the news-named places.
- Look for located, timed flood photos to allow a real accuracy check.
- Try a second city (Port Harcourt).

## Changes in version 1.1 (19 December 2026)
- Research question and headline narrowed to measured change on one pass; headline now uses observed-land shares on the east test half.
- "Control days" renamed: wet comparison (similar 48-hour total, not "equally rainy") and relatively dry comparison; they also informed the threshold choice.
- Threshold search committed as code with its full table; VV/VH comparison added.
- August baseline described as after-event (retrospective), with the January check alongside.
- Double bounce described as one possible explanation, with layover, shadow and building orientation named.
- Persistence "chance" replaced with the overall rate and a note on clumped radar patterns.
- Named-place results stated in full, including that only two of five were above average.
- Conditions that would have shown the result wrong are now listed.
- STAC catalogue now includes the backscatter pictures it describes, checked against the receipt fingerprints.

*Contains modified Copernicus Sentinel data (2026), processed in Google Earth Engine. JRC Global Surface Water © EC JRC/Google. NASA GPM IMERG. Place positions © OpenStreetMap contributors.*
