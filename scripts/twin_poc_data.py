"""Clip the twin viewer's data to one neighbourhood for the visual proof of concept (web/twin/poc.html).

Reads only the files `scripts/twin.py web` already wrote to web/twin/data/ and writes web/twin/data/poc.js.
No new measurements: every geometry and number is a subset of the published viewer data.

Usage: .venv/bin/python scripts/twin_poc_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

from shapely.geometry import box, mapping, shape

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "twin" / "data"
# Largest brightening patch of 30 June (17.8 ha near 6.4516 N, 3.5331 E, see docs/twin/PLANNER-BRIEF.md)
# plus the lagoon edge to the north. West (practice) half of the study area.
BBOX = (3.5250, 6.4440, 3.5420, 6.4640)


def load(name: str) -> dict:
    text = (DATA / name).read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1 :].strip().rstrip(";"))


def rnd(geom: dict, nd: int = 6) -> dict:
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(v, nd) for v in c]

    return {"type": geom["type"], "coordinates": r(geom["coordinates"])}


def clip_fc(features: list[dict], keep=None, cut: bool = False) -> list[dict]:
    rect = box(*BBOX)
    out = []
    for f in features:
        g = shape(f["geometry"])
        if not g.intersects(rect):
            continue
        if cut:
            g = g.intersection(rect)
            if g.is_empty or g.geom_type == "GeometryCollection":
                continue
        props = {k: f["properties"][k] for k in keep if k in f["properties"]} if keep else {}
        out.append({"type": "Feature", "properties": props, "geometry": rnd(mapping(g))})
    return out


def main() -> None:
    summary = load("summary.js")
    ctx = load("context.js")
    keep_b = ["id", "type", "h", "hs", "rp", "dw", "nr"] + [f"o{i}" for i in range(len(summary["items"]))]
    rect = box(*BBOX)
    signals = {}
    for item_id, fc in load("signals.js").items():
        signals[item_id] = clip_fc(fc["features"], cut=True)
    water = shape(ctx["persistent_water"]).intersection(rect)
    poc = {
        "note": "Subset of the R1 viewer data for one neighbourhood; no new measurements.",
        "bbox": BBOX,
        "items": [i["item_id"] for i in summary["items"]],
        "buildings": clip_fc(load("buildings.js")["features"], keep_b),
        "buildings_ob": clip_fc(load("buildings_ob.js")["features"], keep_b + ["conf"]),
        "roads": clip_fc(load("roads.js")["features"], ["class", "name"], cut=True),
        "signals": signals,
        "water": {"type": "Feature", "properties": {}, "geometry": rnd(mapping(water))},
    }
    out = DATA / "poc.js"
    out.write_text("window.TWIN_POC = " + json.dumps(poc, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: {out.stat().st_size / 1e6:.2f} MB; "
          f"OSM {len(poc['buildings'])}, Open Buildings {len(poc['buildings_ob'])}, roads {len(poc['roads'])}")


if __name__ == "__main__":
    main()
