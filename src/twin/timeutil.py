"""Time handling: store UTC ISO 8601 ending in Z, display West Africa Time (WAT = UTC+1, no DST)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

WAT = timezone(timedelta(hours=1), "WAT")


def parse_utc(text: str) -> datetime:
    """Parse '2026-06-30T05:29:17Z'. Naive or non-UTC strings are rejected, not guessed."""
    if not isinstance(text, str) or not text.endswith("Z"):
        raise ValueError(f"timestamp must be UTC ISO 8601 ending in Z: {text!r}")
    return datetime.fromisoformat(text[:-1] + "+00:00")


def to_utc_z(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise ValueError("naive datetime: timezone unknown")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_wat(text: str) -> str:
    """'2026-06-30T05:29:17Z' -> '2026-06-30 06:29 WAT'."""
    return parse_utc(text).astimezone(WAT).strftime("%Y-%m-%d %H:%M WAT")


def check_reference_window(event_utc: str, ref_start: str, ref_end: str, mode: str) -> str:
    """Classify the reference window relative to the event.

    mode 'retrospective' allows a reference after the event (the V1 August median) but labels it so.
    mode 'prospective' (forward monitoring) rejects any reference that is not entirely before the event.
    Returns 'before-event' or 'after-event (retrospective)'.
    """
    if mode not in ("retrospective", "prospective"):
        raise ValueError("mode must be 'retrospective' or 'prospective'")
    event_day = parse_utc(event_utc).date()
    start, end = date.fromisoformat(ref_start), date.fromisoformat(ref_end)
    if end <= start:
        raise ValueError("reference window end must be after its start")
    if end <= event_day:  # end is exclusive in the V1 receipts
        return "before-event"
    if mode == "prospective":
        raise ValueError(f"reference window {ref_start}..{ref_end} is not before the event "
                         f"{event_day}; forward monitoring cannot use future data")
    return "after-event (retrospective)"
