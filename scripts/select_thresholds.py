"""M3 rule search (decision S26), as a script: derive the two label thresholds from the PRACTICE (west) side.

Until 2026-12-14 this search was done by hand and only its result was written into configs/case_lekki5km.json
(labels.how_chosen). An external review asked for it to be re-runnable. It uses only the west half and the two
control days (10 Sep wet, 22 Sep dry); the flood day and the east half are never read.

change_db: smallest 0.5 dB step where BOTH controls give <= 1% "louder" practice-side land (false alarms).
water_db:  the highest whole dB where <= 1% of practice-side land is below it in the smoothed August reference.
Both use the 5-pixel smoothing window from the card. Note (S29): that window was chosen earlier by looking at
the whole square, so it is an input here, not something this search sets.

Writes evidence/m3_threshold_search_5km.csv (every candidate, not just the winner) and checks the result
against the card. Usage: .venv/bin/python scripts/select_thresholds.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import water  # noqa: E402

MAX_RATE = 0.01
CHANGE_CANDIDATES = [x / 2 for x in range(4, 13)]        # 2.0 ... 6.0 dB in 0.5 dB steps
WATER_CANDIDATES = list(range(-25, -9))                  # -25 ... -10 dB, whole numbers


def louder_rate(diff: np.ndarray, mask: np.ndarray, change_db: float) -> float:
    """Share of masked pixels whose event-minus-reference difference exceeds change_db."""
    return float(np.mean(diff[mask] > change_db))


def select_change_db(diffs: list[np.ndarray], mask: np.ndarray, candidates=CHANGE_CANDIDATES,
                     max_rate: float = MAX_RATE) -> tuple[float, list[dict]]:
    """Smallest candidate where every control's false-'louder' rate is <= max_rate."""
    rows, chosen = [], None
    for c in sorted(candidates):
        rates = [louder_rate(d, mask, c) for d in diffs]
        ok = all(r <= max_rate for r in rates)
        rows.append({"change_db": c, "rates": rates, "passes": ok})
        if ok and chosen is None:
            chosen = c
    if chosen is None:
        raise ValueError("no candidate keeps every control at or below the false-alarm limit")
    return chosen, rows


def select_water_db(reference: np.ndarray, mask: np.ndarray, candidates=WATER_CANDIDATES,
                    max_rate: float = MAX_RATE) -> tuple[float, list[dict]]:
    """Highest candidate where <= max_rate of masked land is darker than it in the reference."""
    rows, chosen = [], None
    for w in sorted(candidates):
        share = float(np.mean(reference[mask] < w))
        ok = share <= max_rate
        rows.append({"water_db": w, "share_below": share, "passes": ok})
        if ok:
            chosen = w
    if chosen is None:
        raise ValueError("every candidate puts more than the limit of land below it")
    return float(chosen), rows


def main() -> int:
    card = __import__("json").loads((ROOT / "configs/case_lekki5km.json").read_text(encoding="utf-8"))
    a = ROOT / "outputs/aligned"
    nd, size = card["output"]["nodata"], card["labels"]["smooth_px"]
    with rasterio.open(a / f"{card['case_id']}_jrc_water_occurrence.tif") as f:
        occ = f.read(1)
    areas = water.split_areas(occ.shape, int(round(card["split"]["gap_m"] / card["output"]["pixel_size_m"])),
                              card["split"]["practice_side"])
    diffs, seen_all = [], np.ones(occ.shape, bool)
    for case in ("lagos-lekki-5km-control-wet-2026-09-10", "lagos-lekki-5km-control-dry-2026-09-22"):
        with rasterio.open(a / f"{case}_event.tif") as e, rasterio.open(a / f"{case}_reference.tif") as r:
            ev, rf = water.smooth_db(e.read(1), size, nd), water.smooth_db(r.read(1), size, nd)
        seen_all &= (ev != nd) & (rf != nd)
        diffs.append(np.where((ev != nd) & (rf != nd), ev - rf, 0.0))
    practice_land = (areas == water.PRACTICE) & (occ == 0) & seen_all
    change_db, crow = select_change_db(diffs, practice_land)
    with rasterio.open(a / f"{card['case_id']}_reference.tif") as r:   # the August median, shared reference
        ref = water.smooth_db(r.read(1), size, nd)
    water_db, wrow = select_water_db(ref, practice_land & (ref != nd))
    always = (areas == water.PRACTICE) & (occ > card["labels"]["persistent_pct"]) & (ref != nd)
    catch = float(np.mean(ref[always] < water_db)) if always.any() else float("nan")

    out = ROOT / "evidence/m3_threshold_search_5km.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["rule", "candidate_db", "wet_control_pct", "dry_control_pct", "practice_land_below_pct", "passes", "chosen"])
        for r in crow:
            w.writerow(["change_db", r["change_db"], f"{100 * r['rates'][0]:.2f}", f"{100 * r['rates'][1]:.2f}", "",
                        r["passes"], r["change_db"] == change_db])
        for r in wrow:
            w.writerow(["water_db", r["water_db"], "", "", f"{100 * r['share_below']:.2f}", r["passes"], r["water_db"] == water_db])
    print(f"practice-side land cells: {int(practice_land.sum()):,}")
    print(f"change_db = {change_db} dB  (card: {card['labels']['change_db']})")
    print(f"water_db  = {water_db} dB  (card: {card['labels']['water_db']}); catches {100 * catch:.0f}% of practice-side JRC always-water")
    print(f"wrote {out.relative_to(ROOT)}")
    same = change_db == card["labels"]["change_db"] and water_db == card["labels"]["water_db"]
    print("MATCHES the committed rules" if same else "DIFFERS from the committed rules: investigate before using")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
