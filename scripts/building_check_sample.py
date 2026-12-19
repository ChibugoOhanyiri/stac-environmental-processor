"""Blind accuracy sample for the building presence check (T12). Optional; needs a person to label.

make:  draws 200 footprints (seed 42): 50 each of coast/town x drawn/not drawn, shuffled. Writes
       docs/twin/building_check/sample.csv (what to label; no hint of the check's answer) and
       docs/twin/building_check/key.csv (the check's answer; do not open while labelling).
page:  writes docs/twin/building_check/check.html, a self-contained clicking page (double-click to open): one
       footprint at a time on Esri satellite imagery, buttons Building / No building / Unsure, answers kept in the
       browser and downloadable as building_check_labels.csv. The page carries no hint of the check's answer.
score: reports how often the check agreed with the labeller, overall and per stratum. Labels come from the label
       column of sample.csv, or from a downloaded labels file given as a path. Unsure rows are counted but left
       out of the agreement.

Usage: .venv/bin/python scripts/building_check_sample.py make|page|score [labels.csv]
"""

from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web/twin/data"
OUT = ROOT / "docs/twin/building_check"
COAST_LAT = 6.430  # coastal strip south of this latitude


def load(name: str) -> list[dict]:
    t = (DATA / name).read_text(encoding="utf-8")
    return json.loads(t[t.index("=") + 1 :].strip().rstrip(";"))["features"]


def centre(f: dict) -> tuple[float, float]:
    g = f["geometry"]
    ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
    return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


def make() -> int:
    feats = [("OpenStreetMap", f) for f in load("buildings.js")] + [("Google Open Buildings", f) for f in load("buildings_ob.js")]
    strata: dict[tuple[str, bool], list] = {}
    for src, f in feats:
        lon, lat = centre(f)
        strata.setdefault(("coast" if lat < COAST_LAT else "town", not f["properties"].get("nr")), []).append((src, f, lon, lat))
    rng = random.Random(42)
    picks = []
    for key in sorted(strata):
        picks += [(key, *x) for x in rng.sample(strata[key], 50)]
    rng.shuffle(picks)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "sample.csv", "w", newline="", encoding="utf-8") as fs, open(OUT / "key.csv", "w", newline="", encoding="utf-8") as fk:
        ws = csv.writer(fs, lineterminator="\n")
        wk = csv.writer(fk, lineterminator="\n")
        ws.writerow(["sample_id", "footprint_id", "source", "lon", "lat", "map_link", "label", "imagery_date_used", "notes"])
        wk.writerow(["sample_id", "zone", "drawn_in_3d"])
        for n, ((zone, drawn), src, f, lon, lat) in enumerate(picks, 1):
            link = f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=20/{lat:.6f}/{lon:.6f}"
            ws.writerow([n, f["properties"]["id"], src, f"{lon:.6f}", f"{lat:.6f}", link, "", "", ""])
            wk.writerow([n, zone, "yes" if drawn else "no"])
    print(f"wrote {OUT.relative_to(ROOT)}/sample.csv and key.csv ({len(picks)} footprints)")
    return 0


def page() -> int:
    geoms = {f["properties"]["id"]: f["geometry"] for name in ("buildings.js", "buildings_ob.js") for f in load(name)}
    items = []
    for r in csv.DictReader(open(OUT / "sample.csv", encoding="utf-8")):
        # Blind: only the sample number, source, centre and outline. No radar or Dynamic World values.
        items.append({"n": int(r["sample_id"]), "src": r["source"], "lon": float(r["lon"]), "lat": float(r["lat"]),
                      "g": geoms[r["footprint_id"]]})
    html = (Path(__file__).with_name("building_check_page.html").read_text(encoding="utf-8")
            .replace("__ITEMS__", json.dumps(items, separators=(",", ":"))))
    (OUT / "check.html").write_text(html, encoding="utf-8")
    print(f"wrote {(OUT / 'check.html').relative_to(ROOT)} ({len(items)} footprints); open it in Chrome")
    return 0


def score() -> int:
    key = {r["sample_id"]: r for r in csv.DictReader(open(OUT / "key.csv", encoding="utf-8"))}
    if len(sys.argv) > 2:
        rows = [r for r in csv.DictReader(open(Path(sys.argv[2]).expanduser(), encoding="utf-8")) if r["label"].strip()]
    else:
        rows = [r for r in csv.DictReader(open(OUT / "sample.csv", encoding="utf-8")) if r["label"].strip()]
    if not rows:
        print("no labels yet: fill the label column with yes / no / unsure")
        return 1
    tally: dict[str, list[int]] = {}
    unsure = 0
    for r in rows:
        lab = r["label"].strip().lower()
        if lab not in ("yes", "no"):
            unsure += 1
            continue
        k = key[r["sample_id"]]
        agree = (lab == "yes") == (k["drawn_in_3d"] == "yes")
        for g in ("all", f"{k['zone']} / drawn={k['drawn_in_3d']}"):
            tally.setdefault(g, [0, 0])
            tally[g][0] += agree
            tally[g][1] += 1
    for g, (a, n) in sorted(tally.items()):
        print(f"{g:28s} agreement {a}/{n} = {100 * a / n:.0f}%")
    print(f"labelled {len(rows)}, unsure {unsure}")
    return 0


if __name__ == "__main__":
    sys.exit({"make": make, "page": page, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "make"]())
