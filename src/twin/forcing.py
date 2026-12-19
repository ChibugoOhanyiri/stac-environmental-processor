"""Rain forcing arithmetic and series validation (series.csv contract, Lekki-STAC/03-SYSTEM.md).

depth (mm) = intensity (mm/h) x duration (h)
gross volume (m3) = depth (mm) x area (m2) / 1000
A missing interval is never treated as dry: totals over a window with gaps return None unless the
caller explicitly accepts partial coverage, and the gap minutes are always reported.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from twin.timeutil import parse_utc

SERIES_FIELDS = ["station_or_cell", "start_utc", "end_utc", "variable", "value", "unit", "source_id", "datum", "qc"]
KINDS = {"intensity": "mm/h", "depth": "mm"}


def interval_depth_mm(value: float, unit: str, duration_h: float) -> float:
    if duration_h <= 0:
        raise ValueError("duration must be positive")
    if value is None or value < 0:
        raise ValueError("rain must be a non-negative number")
    if unit == "mm/h":
        return value * duration_h
    if unit == "mm":
        return value
    raise ValueError(f"unknown rain unit {unit!r}: declare mm/h (intensity) or mm (incremental depth)")


def gross_volume_m3(depth_mm: float, area_m2: float) -> float:
    if depth_mm < 0 or area_m2 < 0:
        raise ValueError("depth and area must be non-negative")
    return depth_mm * area_m2 / 1000.0


def runoff_screening_m3(gross_m3: float, coefficient: float, source: str) -> dict:
    """Volume-only screening estimate. The coefficient must be sourced; it is not a local observation."""
    if not 0.0 <= coefficient <= 1.0:
        raise ValueError("runoff coefficient must be between 0 and 1")
    if not source:
        raise ValueError("runoff coefficient needs a cited source")
    return {"runoff_m3": gross_m3 * coefficient, "coefficient": coefficient, "coefficient_source": source,
            "status": "screening volume only; not a hydrograph"}


def validate_series(rows: list[dict]) -> list[dict]:
    """Parse and check rows; raise ValueError on bad timestamps, units, duplicates or overlaps.
    Returns rows sorted by start with parsed datetimes added (_start, _end, _hours)."""
    out = []
    for i, r in enumerate(rows):
        for f in SERIES_FIELDS:
            if f not in r:
                raise ValueError(f"row {i}: missing field {f}")
        s, e = parse_utc(r["start_utc"]), parse_utc(r["end_utc"])
        if e <= s:
            raise ValueError(f"row {i}: end not after start")
        if r["unit"] not in KINDS.values():
            raise ValueError(f"row {i}: unit {r['unit']!r} not mm/h or mm")
        if r["value"] in ("", None):
            raise ValueError(f"row {i}: empty value; omit the row and let it count as missing")
        v = float(r["value"])
        if v < 0:
            raise ValueError(f"row {i}: negative rain")
        out.append({**r, "value": v, "_start": s, "_end": e, "_hours": (e - s).total_seconds() / 3600})
    out.sort(key=lambda r: (r["station_or_cell"], r["_start"]))
    for a, b in zip(out, out[1:]):
        if a["station_or_cell"] == b["station_or_cell"] and b["_start"] < a["_end"]:
            kind = "duplicate" if b["_start"] == a["_start"] else "overlapping"
            raise ValueError(f"{kind} intervals at {b['start_utc']} for {b['station_or_cell']}")
    return out


def window_total(rows: list[dict], start_utc: str, end_utc: str, allow_partial: bool = False) -> dict:
    """Total depth (mm) in [start, end) from validated rows of ONE station/cell, pro-rating partial overlaps.
    Missing time is reported; total is None if any is missing and allow_partial is False."""
    ws, we = parse_utc(start_utc), parse_utc(end_utc)
    if we <= ws:
        raise ValueError("window end must be after start")
    total, covered = 0.0, timedelta(0)
    for r in rows:
        s, e = max(r["_start"], ws), min(r["_end"], we)
        if e <= s:
            continue
        frac = (e - s) / (r["_end"] - r["_start"])
        total += interval_depth_mm(r["value"], r["unit"], r["_hours"]) * frac
        covered += e - s
    missing_min = ((we - ws) - covered).total_seconds() / 60
    complete = missing_min < 1e-9
    return {"depth_mm": total if (complete or allow_partial) else None, "covered_depth_mm": total,
            "missing_minutes": missing_min, "complete": complete}


def to_iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")
