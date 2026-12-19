"""Review follow-up (2026-12-14): does the result depend on using VV? Compare VV and VH on the same pixels.

Sentinel-1 records two polarisations. VV (sent and received vertically) is the usual choice for water and
double bounce. VH (sent vertically, received horizontally) responds more to volume scattering such as
vegetation and rough, cluttered surfaces. The study only used VV (decision in configs/case_lekki5km.json).

Fair comparison: VH is not judged with the VV threshold. For each band the SAME rule as S26 picks its own change
threshold on the practice (west) half and the two control days only (smallest 0.5 dB step with <= 1% false
"louder" on both controls). Then the share of east test-half land that got louder is reported for every date.
Same 5-pixel smoothing, linear power, never-water land (JRC occurrence 0), observed pixels only.

Writes evidence/polarisation_vv_vh_5km.csv. Exploratory; it does not change the published labels.
Usage: .venv/bin/python scripts/polarisation_check.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import select_thresholds as st  # noqa: E402
import water  # noqa: E402

A = ROOT / "outputs/aligned"
CASES = {"30 Jun (flood morning)": "lagos-lekki-5km-2026-06-30",
         "12 Jul (next heavy rain)": "lagos-lekki-5km-after-2026-07-12",
         "10 Sep (wet comparison)": "lagos-lekki-5km-control-wet-2026-09-10",
         "22 Sep (relatively dry comparison)": "lagos-lekki-5km-control-dry-2026-09-22",
         "4 Oct": "lagos-lekki-5km-newscene-2026-10-04", "16 Oct": "lagos-lekki-5km-newscene-2026-10-16",
         "28 Oct": "lagos-lekki-5km-newscene-2026-10-28", "9 Nov": "lagos-lekki-5km-newscene-2026-11-09",
         "21 Nov": "lagos-lekki-5km-newscene-2026-11-21", "3 Dec": "lagos-lekki-5km-newscene-2026-12-03"}
CONTROLS = ("10 Sep (wet comparison)", "22 Sep (relatively dry comparison)")


def main() -> int:
    card = json.loads((ROOT / "configs/case_lekki5km.json").read_text(encoding="utf-8"))
    nd, size = card["output"]["nodata"], card["labels"]["smooth_px"]
    with rasterio.open(A / f"{card['case_id']}_jrc_water_occurrence.tif") as f:
        occ = f.read(1)
    areas = water.split_areas(occ.shape, int(round(card["split"]["gap_m"] / card["output"]["pixel_size_m"])),
                              card["split"]["practice_side"])
    land = occ == 0
    diffs, seen = {}, {}
    for name, case in CASES.items():
        with rasterio.open(A / f"{case}_event.tif") as e, rasterio.open(A / f"{case}_reference.tif") as r:
            for band, i in (("VV", 1), ("VH", 2)):
                ev, rf = water.smooth_db(e.read(i), size, nd), water.smooth_db(r.read(i), size, nd)
                ok = (ev != nd) & (rf != nd)
                diffs[(name, band)], seen[(name, band)] = np.where(ok, ev - rf, 0.0), ok
    rows, thresholds = [], {}
    for band in ("VV", "VH"):
        mask = (areas == water.PRACTICE) & land & seen[(CONTROLS[0], band)] & seen[(CONTROLS[1], band)]
        thresholds[band], _ = st.select_change_db([diffs[(c, band)] for c in CONTROLS], mask)
    for name in CASES:
        row = {"date": name}
        for band in ("VV", "VH"):
            test = (areas == water.TEST) & land & seen[(name, band)]
            d = diffs[(name, band)][test]
            row[f"{band}_threshold_db"] = thresholds[band]
            row[f"{band}_louder_pct"] = round(100 * float(np.mean(d > thresholds[band])), 2)
            row[f"{band}_median_change_db"] = round(float(np.median(d)), 2)
        rows.append(row)
    for band in ("VV", "VH"):
        worst = max(r[f"{band}_louder_pct"] for r in rows if r["date"] in CONTROLS)
        for r in rows:
            r[f"{band}_ratio_to_worst_control"] = round(r[f"{band}_louder_pct"] / worst, 1) if worst > 0 else None
    out = ROOT / "evidence/polarisation_vv_vh_5km.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['date']:36s} VV {r['VV_louder_pct']:5.2f}% ({r['VV_ratio_to_worst_control']}x)   "
              f"VH {r['VH_louder_pct']:5.2f}% ({r['VH_ratio_to_worst_control']}x)")
    print(f"thresholds chosen on the practice half: VV {thresholds['VV']} dB, VH {thresholds['VH']} dB")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
