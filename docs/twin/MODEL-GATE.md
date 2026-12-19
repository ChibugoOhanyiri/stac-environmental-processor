# Model readiness review

Case: Lagos (Lekki / Victoria Island) 5 km square, 30 June 2026 ▸ reviewer: Claude (AI), pending Chibugo's review ▸ date 2026-12-12 ▸ intended decision: can a water model make any real claim about this flood? ▸ target support: street-block scale (≤ 30 m), half-hourly.

**Gate result (C0): not ready for real hydraulic claims.** Only synthetic tests and clearly labelled hypothetical scenarios are allowed. The radar findings (R1) are unaffected.

| Evidence | Status | File and source | Error and units | What this permits |
|---|---|---|---|---|
| Catchment and receiving water | Unknown | No drainage-unit map. Receiving water is the Lagos Lagoon / Five Cowries Creek (JRC occurrence layer shows where water has been, not how the land drains) | Catchment boundary unknown; upstream contribution beyond the 5 km square unknown | Nothing beyond "water bodies exist here" |
| Ground survey and datum transform | Missing | Only Copernicus GLO-30 DSM (docs/twin/sources/copdem-glo30-N06E003.json): a surface model (includes roofs, trees), EGM2008 geoid | Vertical accuracy spec < 4 m (90%); 30 m cells. Street flood depths are ~0.1–1 m, so **the terrain error is larger than the depths in question** | Terrain bins as weak context (done in B2). No depth or flow-path claims |
| Drain network, inlets and outlet geometry | Missing | None found publicly; OSM has very few `waterway=drain` lines and no sizes or inverts | — | No drain (SWMM) model |
| Timed rainfall and gaps | Available, coarse | data/context/imerg_v07_lekki5km_2026-06-28_2026-07-01.csv; docs/twin/sources/imerg-v07-lekki5km.json | Satellite estimate, 0.1° (~11 km) cell, 30 min; not a gauge; IMERG error at a single cell can be large | Rain timing and screening volumes (done: 48 h before pass 48.2 mm; peak burst came 2.5 h *after* the 05:29 UTC pass) |
| Lagoon or tidal stage | Missing | No public gauge series for Lagos Lagoon in June 2026 found | Datum unknown | No downstream boundary. Stage only as a named hypothetical |
| Initial conditions and surface parameters | Assumed only | Land cover could come from public maps; soil moisture unknown; 28–29 June rain known from IMERG | Unknown | Hypothetical runs only, with ranges stated |
| Independent observations with times | Weak | News reports with times (evidence/EVENT_EVIDENCE_2026.md); mostly outside the square (e.g. Ojota-Maryland bridge) | Point anecdotes, no depths, no datum | Supports "a flood happened that morning", cannot validate a map |
| Held-out evaluation event or locations | Missing | — | — | No accuracy claims for any model |
| Data rights and privacy | OK for what we have | All sources open (SOURCES.csv). Any future government data must be checked before redistribution | — | Public release of derived results only |

## Engine decision (T06)
- **2D surface flow: ANUGA 4.2.0** (Apache-2.0 licence, Python, installs as a ready-built wheel on this Mac) in the isolated environment `.venv-model` (Python 3.13.16; the project standard is 3.11/3.12, which is why the model tools are kept apart). Pinned in requirements-model.txt.
- Synthetic checks pass (docs/twin/evidence/c1_solver_checks.json; command below): a dry basin stays dry; a closed flat basin stores exactly the rain that fell (720 m³ = 36 mm/h × 0.5 h × 40,000 m², checked by hand); a sloped basin drains and its water budget closes; doubling the grid changes outflow by < 0.1%; halving the time step (CFL 0.9 → 0.5) changes outflow by < 0.1%; raising the downstream water level holds back more water and the budget still closes. Runtime < 1 s per case.
- **Caveat:** for the sloped cases the budget uses ANUGA's own record of water crossing the boundary, so it checks the solver against itself. The flat closed basin is the only fully independent check.
- **Drain network: EPA SWMM via pyswmm 2.2.0 / swmm-toolkit 0.17.0 is BLOCKED on this Mac.** `import swmm.toolkit` works, but loading its solver library is killed by macOS (exit code 137, SIGKILL) on Apple Silicon. Not pursued further because there is no drain geometry to feed it anyway (row above). Revisit only if drainage data arrives.
- No coupled drain + surface model. No comparison with a second 2D solver yet (the kit asks for one before committing to ANUGA for real runs; not needed while only synthetic work is allowed).

## Status per scenario
| Scenario | Status | Why |
|---|---|---|
| Synthetic basins (C1) | **synthetic only**, PASS | Known answers exist |
| 30 June 2026 replay | **unavailable** | No terrain accurate enough, no drains, no lagoon level, no observations to compare |
| S1: 100 mm evenly over 6 h on the DSM | **hypothetical**, not yet run (C2) | Could illustrate where water collects on a roof-including surface; must not be read as street depths |
| S2/S3: changed lagoon level / drain capacity | **hypothetical**, not run | Drain capacity cannot be represented without drain data |

Frozen tolerances (set before any real run): water budget residual < 1% of rain input; grid-doubling and half-time-step change in outflow < 10% and < 2%.

## What would change the status
1. A bare-earth terrain model with vertical error well under 0.5 m (for example a Lagos State LiDAR survey), with its datum.
2. Drain and canal geometry with inverts and outfalls for one drainage unit in the square.
3. A Lagos Lagoon water-level series for 28 June–1 July 2026 with its gauge datum.
4. Timed depth observations (marks, gauge boards, geotagged photos with known heights) at ≥ 10 sites, some held out.
With 1–3 a hypothetical model becomes an event reconstruction; with 4 as well it can be independently evaluated.

Requests drafted (not sent): docs/twin/ACQUISITION-REQUESTS.md.

## Reproduce
```
.venv-model/bin/python scripts/c1_solver_checks.py --out docs/twin/evidence/c1_solver_checks.json
.venv-model/bin/python -m unittest tests.twin_tests.test_c1_solver
```
Expected: 10 lines starting PASS, exit 0. No network, no cost.
