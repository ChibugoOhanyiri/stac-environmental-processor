"""Denominator accounting: every share says what it was divided by.

Denominators, per zone (whole square, practice west, test east, 250 m gap):
  all_pixels         every cell in the zone (what the V1 viewer and M3 CSV used)
  observed           cells seen on both dates (label != 255)
  observed_land      observed cells where JRC water occurrence == 0 ("never water", 1984-2021).
                     Radar brightening can only be assigned on these cells (src/water.py classify),
                     so this is the honest denominator for "share of land that brightened".
Classified "can't tell" stays distinct from nodata ("not observed").
"""
from __future__ import annotations

import numpy as np

from twin.ingest import CLASS_NAMES, LAND_LOUDER, NOT_OBSERVED, PUBLIC_NAMES

ZONES = ("whole", "practice (west)", "test (east)", "gap")


def zone_masks(shape: tuple[int, int], gap_px: int, practice_side: str = "west") -> dict:
    """Same split as src/water.py split_areas: vertical line, centred gap of gap_px columns."""
    h, w = shape
    if not 0 <= gap_px < w:
        raise ValueError("gap_px must be between 0 and the picture width")
    left_end = (w - gap_px) // 2
    right_start = left_end + gap_px
    cols = np.broadcast_to(np.arange(w), shape)
    west, east = cols < left_end, cols >= right_start
    practice, test = (west, east) if practice_side == "west" else (east, west)
    return {"whole": np.ones(shape, bool), "practice (west)": practice, "test (east)": test,
            "gap": ~west & ~east}


def share(numerator: int, denominator: int):
    """Return a fraction, or None when the denominator is zero (reported as unavailable, never 0)."""
    return None if denominator == 0 else numerator / denominator


def zone_accounting(labels: np.ndarray, occurrence: np.ndarray | None, zones: dict, pixel_area_m2: float) -> list[dict]:
    """One dict per zone with raw counts (no rounding) for each denominator and each class."""
    out = []
    observed = labels != NOT_OBSERVED
    land = None if occurrence is None else (occurrence == 0)
    for name in ZONES:
        z = zones[name]
        row = {"zone": name, "all_pixels": int(z.sum()), "observed": int((z & observed).sum()),
               "observed_land": None if land is None else int((z & observed & land).sum()),
               "pixel_area_m2": pixel_area_m2}
        for code, cname in CLASS_NAMES.items():
            row[f"n:{cname}"] = int((z & (labels == code)).sum())
        if land is not None and int((z & (labels == LAND_LOUDER) & ~land).sum()) != 0:
            raise ValueError("brightening found off never-water land: labels and JRC layer disagree")
        out.append(row)
    return out


def metric_rows(run_id: str, layer: str, date_utc: str, acc: list[dict]) -> list[dict]:
    """Rows for metrics.csv (contract in Lekki-STAC/03-SYSTEM.md). value = numerator/denominator."""
    rows = []

    def add(zone, metric, num, den, method, unit="fraction", flag="ok"):
        val = share(num, den) if den is not None else None
        rows.append({"run_id": run_id, "layer": layer, "date_utc": date_utc, "zone_id": zone, "metric": metric,
                     "value": "" if val is None else repr(val), "unit": unit, "numerator": num,
                     "denominator": "" if den is None else den, "method": method,
                     "coverage_fraction": "", "lower": "", "upper": "",
                     "quality_flag": flag if val is not None else "unavailable: zero or missing denominator"})

    for a in acc:
        z = a["zone"]
        cov = share(a["observed"], a["all_pixels"])
        for code, cname in CLASS_NAMES.items():
            if code == NOT_OBSERVED:
                continue
            add(z, f"{PUBLIC_NAMES[code]} / all pixels", a[f"n:{cname}"], a["all_pixels"],
                "pixel count; denominator includes water and unobserved cells (V1 viewer convention)")
        n_b = a[f"n:{CLASS_NAMES[LAND_LOUDER]}"]
        add(z, "radar brightening / observed land", n_b, a["observed_land"],
            "pixel count; land = JRC occurrence 0 and observed on both dates",
            flag="ok" if a["observed_land"] is not None else "unavailable: JRC layer not supplied")
        rows.append({"run_id": run_id, "layer": layer, "date_utc": date_utc, "zone_id": z,
                     "metric": "radar brightening area", "value": repr(n_b * a["pixel_area_m2"]), "unit": "m2",
                     "numerator": n_b, "denominator": "", "method": f"pixel count x {a['pixel_area_m2']} m2",
                     "coverage_fraction": "" if cov is None else repr(cov), "lower": "", "upper": "",
                     "quality_flag": "ok"})
        add(z, "observed / all pixels", a["observed"], a["all_pixels"], "coverage of both-date observation")
    return rows
