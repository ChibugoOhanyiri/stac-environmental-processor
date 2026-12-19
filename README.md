# STAC Environmental Processor: did the satellite see the Lagos flood?

**In one sentence:** a tool that takes a reported flood, finds the radar satellite pictures of it, prepares them the same way every time, and shows what changed on the ground, with a receipt so anyone can check the work.

**See it live:** [3D view of Lekki](https://chibugoohanyiri.github.io/stac-environmental-processor/twin/) · [2D radar map](https://chibugoohanyiri.github.io/stac-environmental-processor/) · [printable report](https://chibugoohanyiri.github.io/stac-environmental-processor/twin/report.html) · [33-second demo video](docs/twin/media/lekki-twin-demo.mp4)

[![3D view of Lekki on the flood morning: radar brightening in amber over real building footprints](docs/twin/media/lekki-twin-screenshot.jpg)](https://chibugoohanyiri.github.io/stac-environmental-processor/twin/)

**Research question:** did the Sentinel-1 radar pass on the morning of the 30 June 2026 Lagos flood record surface change over a 5 × 5 km study area of central Lekki (25 km²) that stands out from comparison days processed the same way, and can that change be packaged as evidence someone else can check?

**Answer, with its limits:** yes, as measured surface change. On the flood morning (Sentinel-1D, 06:29 local time), **9.84% of observed land on the east test half** got much brighter to radar than the August baseline, against **0.76%** on a wet comparison day (10 September: similar 48-hour rain total, no flood reports found) and **0.82%** on a relatively dry comparison day (22 September). Over the whole square it is 9.42% of observed land (about 2.1 km²). It is *measured surface change consistent with the reported flood*, **not** a validated flood map: no source shows where the water was at that time, so no accuracy number is claimed.

**How far the test goes:** the two threshold numbers come from a recorded search on the west practice half that used both comparison days ([scripts/select_thresholds.py](scripts/select_thresholds.py)); the 5 × 5 smoothing window was chosen by looking at the whole square, flood day included, so the east half is a partly held-out check, not a clean one. The August baseline was recorded *after* the flood, so this is a retrospective design; a January dry-season baseline (before the flood, from Sentinel-1A) gives the same picture. Brightening in a city can come from water between buildings (double bounce), but also from construction, vehicles, wet surfaces and radar geometry (layover, shadow, building orientation); this project measures the brightening and does not prove which cause.

| Start here | What it is |
|---|---|
| [REPORT.md](REPORT.md) | The story and results in plain English |
| [2D radar map](https://chibugoohanyiri.github.io/stac-environmental-processor/) ([source](web/index.html)) | Clickable map: switch between the flood day and the comparison days |
| [3D view](https://chibugoohanyiri.github.io/stac-environmental-processor/twin/) ([source](web/twin/index.html)) | Lekki in 3D with buildings, a ten-date timeline and the rain chart |
| [evaluation/ASSESSMENT.md](evaluation/ASSESSMENT.md) | How sure we are, what was tested, failure cases |
| [catalog/](catalog/) | Results as a STAC catalogue (standard "library cards" for satellite data) |
| [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) | Reproducibility checks (a fresh install gives byte-identical files) |

**Status (2026-12-19):** V1 (milestones M1–M8) and the twin extension below are public, with live maps on GitHub Pages ([V1 map](https://chibugoohanyiri.github.io/stac-environmental-processor/), [twin](https://chibugoohanyiri.github.io/stac-environmental-processor/twin/)). **Cost: $0** (free tiers; [cost-ledger.csv](cost-ledger.csv)).
**Built with AI assistance:** the author chose the case and scope, ran the first Earth Engine scripts, made the key decisions and hand-labelled the 200-footprint building audit; Claude (Anthropic) wrote and ran the Python code and drafted documents ([REPORT.md, "Who did what"](REPORT.md#who-did-what)).

## Extension: Lekki flood twin (December 2026)
A second layer on top of the V1 catalogue. It reads the V1 results without changing them and asks what sat on the brightened ground. After the documented inputs have been acquired (see "Three levels of reproduction" below), every step reruns locally from one command-line tool, [scripts/twin.py](scripts/twin.py). State: [docs/twin/STATUS.md](docs/twin/STATUS.md).

- **Fair percentages.** Every share names what it is divided by. On the flood morning 9.4% of observed land brightened (9.8% on the east test half, whose threshold numbers were set without it), against 0.9% and 0.7% on the wet and relatively dry comparison days.
- **Buildings and roads.** 1,490 OpenStreetMap buildings touch flood-day brightening (1,083 with at least a quarter of the footprint inside it; 872–2,850 across the nine rule settings; 2,774 in Google Open Buildings) and 34 km of road, against 167–178 buildings on the comparison days. These maps are from 2026, not the morning of the flood, and overlap does not mean damage.
- **Context and checks.** Modelled population (WorldPop), terrain and slope (Copernicus DEM), nine rule settings and a one-cell position shift all move the numbers, but under every one of the nine settings the flood day stays at least 5 times the comparison days (lowest case 16.2% against 3.0%).
- **Rain timing.** NASA IMERG satellite rain shows 48 mm in the 48 hours before the radar pass. The heaviest burst came about 2.5 hours after the pass.
- **Water model: what-if only.** A 2D flood solver (ANUGA) passes 10 synthetic tests and runs named hypothetical storms (100 mm in 6 hours, higher lagoon, rougher ground, three grid sizes) with closed water budgets. There is no accurate ground survey, drain map or lagoon level for Lekki, so no real flood depths are claimed ([docs/twin/MODEL-GATE.md](docs/twin/MODEL-GATE.md)). Where the model collects water barely matches the radar signal, a recorded negative finding.
- **Viewer.** [web/twin/index.html](web/twin/index.html): a dusk 3D view of Lekki with 26,770 mapped building footprints (OpenStreetMap plus Google Open Buildings for the gaps; footprints with no radar or Dynamic World sign of a building are drawn flat, not in 3D; a stratified visual footprint-presence audit of 200, hand-labelled by the author, found 92% of the 3D ones real and about half of the flat ones real too), the radar signal lit amber, a ten-date timeline (flood morning, next heavy rain, two comparison days and six later passes), a rain chart with the 06:29 pass, side-by-side compare, a Simulate view for the what-if storms, and an inspector for every building. [web/twin/report.html](web/twin/report.html) is the printable report.
- **Refresh.** `scripts/twin.py refresh` checks new radar scenes against the history (same satellite and lane only, no duplicates). A failed update keeps the last good state. Six later passes (4 Oct – 3 Dec 2026) were processed with the same rules: five sit near the comparison days (0.6–1.0% of the test half), and 28 Oct reached 4.1% after 14.8 mm of rain, against 9.84% on the flood morning after 48 mm. 28 Oct is held in a review queue (`scripts/twin.py review`) and not called a flood.
- **Gaps.** No timed water depths, flood outlines, drain plans or lagoon levels are public for this morning, so the model is never replayed against the event and nothing is validated ([LIMITATIONS](docs/twin/LIMITATIONS.md)).
- **Demo.** A 33-second silent screen recording: [docs/twin/media/lekki-twin-demo.mp4](docs/twin/media/lekki-twin-demo.mp4).

```text
.venv/bin/python scripts/twin.py audit        # V1 files unchanged
.venv/bin/python scripts/twin.py inventory    # A1 shares with named denominators
.venv/bin/python scripts/twin.py exposure     # B1 buildings and roads (needs the OSM extract: docs/twin/RUNBOOK.md)
.venv/bin/python scripts/twin.py context      # B2 population, terrain, sensitivity
.venv/bin/python scripts/twin.py web          # B3 viewer data
.venv/bin/python scripts/twin.py bundle       # B4 safety scan and release copy
python3 -m http.server 8765 --bind 127.0.0.1 --directory web    # then open http://127.0.0.1:8765/twin/
```
Write-ups: [METHODS](docs/twin/METHODS.md), [RESULTS](docs/twin/RESULTS.md), [LIMITATIONS](docs/twin/LIMITATIONS.md), [ARCHITECTURE](docs/twin/ARCHITECTURE.md), [one-page planner brief](docs/twin/PLANNER-BRIEF.md). Decisions T01–T14 in [DECISIONS.md](DECISIONS.md). Built with AI assistance: Claude wrote and ran the code under the author's direction.

## Run it
**Three levels of reproduction.**
1. **Inspect (offline, no account):** clone the repository and open `web/index.html`, `web/twin/index.html`, `catalog/` (STAC catalogue with label and backscatter COGs) and the receipts in `evidence/runs/`. Nothing to install.
2. **Rerun from cached inputs (offline, Python only):** with the aligned GeoTIFFs in `outputs/aligned/` (rebuilt by level 3, or byte-identical to the SHA-256 in each receipt), rerun labels, sensitivity, threshold search, catalogue and viewer with the commands below. Most tests run here.
3. **Acquire from the cloud (needs a free Earth Engine noncommercial project):** `src/preprocess.py` fetches the Sentinel-1 scenes named in each settings card. The twin also needs the OpenStreetMap extract and other public layers listed in [docs/twin/RUNBOOK.md](docs/twin/RUNBOOK.md).

**Who does what:** Earth Engine selects the scenes, applies its standard Sentinel-1 GRD preparation (calibration, thermal-noise removal, terrain correction to 10 m), builds the August median and exports the two aligned pictures. Local Python then does everything else: smoothing, labels, practice/test split, threshold search, sensitivity checks, STAC catalogue, viewers and the twin.

From the project folder on macOS (Python 3.13 from Homebrew):
```text
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env            (then put your Earth Engine project ID in .env)
.venv/bin/python -c "import ee; ee.Authenticate(auth_mode='localhost')"
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python src/preprocess.py --config configs/case.json --dry-run
.venv/bin/python src/preprocess.py --config configs/case.json
```
Then the M3–M5 steps (5 km Lekki square; each command is explained in its file's header):
```text
.venv/bin/python src/preprocess.py --config configs/case_lekki5km.json      (also the control_*, after_*, dryseason_ref_* cards)
.venv/bin/python scripts/make_labels.py          (pixel labels + fig15)
.venv/bin/python scripts/sensitivity.py          (M4 rule-choice check)
.venv/bin/python src/catalog.py                  (STAC catalogue in catalog/, schema-validated)
cd catalog && ../.venv/bin/rustac serve collection.json --load-collection-items     (local search API, port 7822)
.venv/bin/python scripts/api_check.py            (in another terminal: tests searches, writes API_CAPABILITIES.md)
.venv/bin/python scripts/build_viewer.py         (then open web/index.html in a browser: the clickable map)
```
On Windows, use `py -m venv .venv` and `.venv\Scripts\python` instead. The last command saves two aligned GeoTIFFs and a receipt in `outputs/aligned/`. On the Mac, `outputs` is a shortcut (symlink) to `../stac-outputs`, so generated files live outside the repository. To study another place or date, copy `configs/case.json` and edit the copy; the code does not change. Receipts from real runs: [evidence/runs/](evidence/runs/README.md).


## Read in this order
1. INVESTIGATION.md — evidence and unresolved choices.
2. ARCHITECTURE.md and DATA_AND_VALIDATION.md — implementation and scientific methods.
3. COSTS_AND_OPERATIONS.md — free options, budget and maintenance.


**Primary user:** An environmental GIS analyst investigating a documented flood event retrospectively. This is a portfolio research tool, not an emergency-warning service.

**Geography:** Lagos, flood of 30 June 2026 (Lekki and Victoria Island focus). Chosen 2026-09-27 from dated news and official statements plus a same-morning radar pass. Analysis area: a 5 km square of central Lekki (decision S22), after a 1 km square around Orchid Road. Pixel-level suitability checked in M1–M4.

**Capabilities:** Python, raster operations, metadata standards, cloud processing, reproducibility and scientific evaluation.

No measured accuracy or impact is claimed. Read the current milestone status before running code. This folder does not depend on either of the other projects.


`LICENSING.md` records the publication gate. No service has been purchased. Both maps are hosted free on GitHub Pages.

See GLOSSARY.md for short explanations of the main technical terms.
