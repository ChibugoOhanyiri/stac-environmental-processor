"""D2: review queue, model invalidation and versioned feedback.

The queue is rebuilt from the current state every time; nothing in it changes a result by itself.
A person closes an item by adding a row to the feedback file (append-only CSV: key, decision, note,
reviewer, date_utc). The queue run records the feedback file's checksum, so every decision is tied to
the exact queue version it answered.
"""

from __future__ import annotations

import csv
from pathlib import Path

FEEDBACK_FIELDS = ["key", "decision", "note", "reviewer", "date_utc"]
DECISIONS = {"accept", "reject", "defer", "note"}


def model_status(ledgers: dict[str, dict], dem_sha_now: str, rain_series_used: bool = False) -> list[dict]:
    """One queue item per hypothetical scenario whose terrain input no longer matches the current DEM.

    The C2 scenarios use a uniform hypothetical storm, not an observed rain series, so a new rain series does not
    invalidate them (`rain_series_used` False). If a future scenario uses a series, it must be rerun when it changes.
    """
    out = []
    for name, L in sorted(ledgers.items()):
        if L.get("dem_sha256") != dem_sha_now:
            out.append({"key": f"model:{name}", "kind": "model out of date",
                        "detail": f"scenario {name} was run on DEM {str(L.get('dem_sha256'))[:12]}; current DEM is {dem_sha_now[:12]}. Rerun C2 before showing it."})
        if rain_series_used:
            out.append({"key": f"model-rain:{name}", "kind": "model out of date",
                        "detail": f"scenario {name} depends on a rain series that changed; rerun."})
    return out


def scene_items(history: list[dict]) -> list[dict]:
    """Recorded scenes that still need a decision: discovered but not processed, or flagged by the refresh."""
    out = []
    for h in history:
        if h.get("historic_case"):
            continue
        if h.get("status") != "processed":
            out.append({"key": f"scene:{h['identity']}", "kind": "scene not processed",
                        "detail": f"{h['acquired_utc']} recorded by the refresh ({h.get('status')}); process it or record why not."})
    return out


def unusual_items(summary_items: list[dict], control_ids: list[str], factor: float = 2.0) -> list[dict]:
    """Later passes whose east-test brightening is more than `factor` x the highest control: check rain and reports.
    Never a flood claim; it only asks a person to look."""
    def share(it):
        a = it["accounting"]["test (east)"]
        return 100 * a["n:land got louder"] / a["observed_land"] if a["observed_land"] else 0.0
    ctl = [share(i) for i in summary_items if i["item_id"] in control_ids]
    if not ctl:
        return []
    top = max(ctl)
    out = []
    for it in summary_items:
        if it.get("role") != "newer observation":
            continue
        s = share(it)
        if s > factor * top:
            rain = it.get("rain_48h_mm")
            out.append({"key": f"unusual:{it['item_id']}", "kind": "unusual brightening",
                        "detail": f"{it['observed_at_wat']}: {s:.2f}% of observed land in the east test half, controls at most {top:.2f}%; "
                                  f"rain in the 48 h before {'unknown' if rain is None else str(rain) + ' mm'}. Look for dated reports or photos; do not call it a flood."})
    return out


def read_feedback(path: Path) -> list[dict]:
    if not Path(path).is_file():
        return []
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for n, r in enumerate(rows, 2):
        if set(FEEDBACK_FIELDS) - set(r):
            raise ValueError(f"{path}: missing columns {sorted(set(FEEDBACK_FIELDS) - set(r))}")
        if r["decision"] not in DECISIONS:
            raise ValueError(f"{path} line {n}: decision must be one of {sorted(DECISIONS)}")
    return rows


def apply_feedback(queue: list[dict], feedback: list[dict]) -> list[dict]:
    """Latest decision per key wins; 'note' keeps an item open. Feedback for keys no longer in the queue is kept
    in the record as history, not dropped."""
    latest = {}
    for r in feedback:
        latest[r["key"]] = r
    out = []
    for q in queue:
        f = latest.get(q["key"])
        closed = bool(f and f["decision"] in ("accept", "reject"))
        out.append({**q, "status": "closed" if closed else "open", "decision": f["decision"] if f else "",
                    "decided_by": f["reviewer"] if f else "", "decided_utc": f["date_utc"] if f else "", "decision_note": f["note"] if f else ""})
    return out
