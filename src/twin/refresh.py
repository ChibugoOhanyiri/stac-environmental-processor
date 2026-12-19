"""D1: local refresh and observation history for new radar scenes (manual, offline-first).

The history is a verified run (ticket D1) holding observations.json; the pointer "observations" names
the current one and keeps the previous for rollback. A refresh never edits files in place:
    current history + candidate scenes -> plan (pure) -> new staged run -> verify -> move pointer.
A failed build leaves the previous history current and appends to a failure log.

Rules (from 05-TWIN-AND-HYDRAULICS / 08-TESTS-AND-OPERATIONS and decision S17):
- compatible = same satellite, orbit direction, relative orbit and polarisations as the case, and the
  scene footprint covers the whole study square;
- duplicate = scene identity and content version already recorded (Sentinel-1 "_COG" copies are the
  same content as the original product);
- revised = same acquisition, different product version (reprocessed, or another archive's copy such as
  CDSE vs Earth Engine): recorded as a new version;
  if it touches a historic case scene it is flagged for review, never silently swapped in;
- late = compatible, new, but acquired before the current watermark (arrived out of order);
- bad checksum = a candidate that declares a file hash that does not match the file: rejected;
- stale = the newest processed observation is older than max_age_days at "now" (age, not fetch failure).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from twin.ingest import sha256
from twin.timeutil import parse_utc

S1_ID = re.compile(
    r"^(?P<mission>S1[A-D])_(?P<mode>IW|EW|SM)_(?P<ptype>GRDH|GRDM|SLC_)_1S(?P<pol>DV|SV|DH|SH)_"
    r"(?P<start>\d{8}T\d{6})_(?P<stop>\d{8}T\d{6})_(?P<orbit>\d{6})_(?P<take>[0-9A-F]{6})_(?P<uid>[0-9A-F]{4})"
    r"(?P<cog>_COG)?$"
)
POLS = {"DV": ["VV", "VH"], "SV": ["VV"], "DH": ["HH", "HV"], "SH": ["HH"]}


class RefreshError(ValueError):
    pass


@dataclass(frozen=True)
class Scene:
    source_id: str
    identity: str  # same acquisition, any processing version
    version: str  # product unique id; changes when the product is reprocessed
    acquired_utc: str
    platform: str
    orbit_direction: str
    relative_orbit: int
    polarizations: tuple
    bbox: tuple | None = None
    local_path: str | None = None
    declared_sha256: str | None = None


def parse_scene(rec: dict) -> Scene:
    """Build a Scene from a STAC-search summary record (evidence/LIVE_2026_RADAR_SUMMARY.json shape)."""
    sid = rec.get("id") or rec.get("source_id")
    m = S1_ID.match(sid or "")
    if not m:
        raise RefreshError(f"not a Sentinel-1 product id: {sid!r}")
    g = m.groupdict()
    acquired = rec.get("datetime_utc") or rec.get("acquired_utc")
    if not acquired:
        raise RefreshError(f"{sid}: acquisition time missing")
    acquired = acquired.replace("+00:00", "Z")
    acquired = acquired if acquired.endswith("Z") else acquired + "Z"
    try:
        parse_utc(acquired.split(".")[0].rstrip("Z") + "Z")  # must be a valid UTC time
    except ValueError as e:
        raise RefreshError(f"{sid}: bad acquisition time {acquired!r}") from e
    try:
        rel_orbit = int(rec["relative_orbit"])
        direction = str(rec["orbit_direction"]).lower()
    except (KeyError, TypeError, ValueError) as e:
        raise RefreshError(f"{sid}: orbit metadata missing") from e
    return Scene(
        source_id=sid,
        identity=_identity(g),
        version=g["uid"],
        acquired_utc=acquired.split(".")[0].rstrip("Z") + "Z",
        platform="sentinel-" + g["mission"][1:].lower(),
        orbit_direction=direction,
        relative_orbit=rel_orbit,
        polarizations=tuple(rec.get("polarizations") or POLS[g["pol"]]),
        bbox=tuple(rec["bbox"]) if rec.get("bbox") else None,
        local_path=rec.get("local_path"),
        declared_sha256=rec.get("sha256"),
    )


def covers(scene_bbox, square_bbox) -> bool:
    if scene_bbox is None:
        return False
    w, s, e, n = scene_bbox
    sw, ss, se, sn = square_bbox
    return w <= sw and s <= ss and e >= se and n >= sn


def compatibility(scene: Scene, rules: dict, square_bbox) -> list[str]:
    why = []
    if scene.platform not in rules["platforms"]:
        why.append(f"platform {scene.platform} not in {rules['platforms']}")
    if scene.orbit_direction != rules["orbit_direction"]:
        why.append(f"orbit {scene.orbit_direction} != {rules['orbit_direction']}")
    if scene.relative_orbit != rules["relative_orbit"]:
        why.append(f"relative orbit {scene.relative_orbit} != {rules['relative_orbit']}")
    missing = [p for p in rules["polarizations"] if p not in scene.polarizations]
    if missing:
        why.append(f"missing polarisation {missing}")
    if not covers(scene.bbox, square_bbox):
        why.append("footprint does not cover the study square")
    return why


def _identity(g: dict) -> str:
    return "_".join([g["mission"], g["mode"], g["ptype"], g["pol"], g["start"], g["stop"], g["orbit"], g["take"]])


def seed_history(items) -> list[dict]:
    """Initial history from the V1 catalogue Items (ingest.LabelItem): scenes already processed into labels."""
    out = []
    for it in items:
        for sid in it.input_image_ids["event"]:
            m = S1_ID.match(sid)
            if not m:
                raise RefreshError(f"{it.item_id}: not a Sentinel-1 product id: {sid!r}")
            out.append(
                {
                    "source_id": sid,
                    "identity": _identity(m.groupdict()),
                    "version": m["uid"],
                    "acquired_utc": it.datetime_utc.split(".")[0].rstrip("Z") + "Z",
                    "status": "processed",
                    "historic_case": True,
                    "item_id": it.item_id,
                    "flags": [],
                }
            )
    return sorted(out, key=lambda r: (r["acquired_utc"], r["source_id"]))


def watermark(history: list[dict]) -> str | None:
    return max((h["acquired_utc"] for h in history), default=None)


def stale_status(history: list[dict], now_utc: str, max_age_days: float) -> dict:
    processed = [h["acquired_utc"] for h in history if h["status"] == "processed"]
    if not processed:
        return {"stale": True, "newest_processed_utc": None, "age_days": None, "reason": "no processed observation"}
    newest = max(processed)
    age = (parse_utc(now_utc) - parse_utc(newest)).total_seconds() / 86400
    return {
        "stale": age > max_age_days,
        "newest_processed_utc": newest,
        "age_days": round(age, 2),
        "max_age_days": max_age_days,
        "reason": "age beyond limit" if age > max_age_days else "within limit",
    }


def plan_refresh(history: list[dict], candidates: list[dict], rules: dict, square_bbox, root: Path | None = None) -> dict:
    """Pure decision step: what each candidate would do. Nothing is written."""
    known = {(h["identity"], h["version"]) for h in history}
    by_identity: dict[str, list[dict]] = {}
    for h in history:
        by_identity.setdefault(h["identity"], []).append(h)
    mark = watermark(history)
    decisions, seen = [], set()
    for rec in candidates:
        try:
            sc = parse_scene(rec)
        except RefreshError as e:
            decisions.append({"source_id": rec.get("id"), "decision": "rejected", "why": [str(e)]})
            continue
        base = {"source_id": sc.source_id, "acquired_utc": sc.acquired_utc}
        if sc.declared_sha256:
            p = (root / sc.local_path) if (root and sc.local_path) else None
            if p is None or not p.is_file():
                decisions.append({**base, "decision": "rejected", "why": ["declared file missing"]})
                continue
            if sha256(p) != sc.declared_sha256:
                decisions.append({**base, "decision": "rejected", "why": ["checksum mismatch"]})
                continue
        why = compatibility(sc, rules, square_bbox)
        if why:
            decisions.append({**base, "decision": "incompatible", "why": why})
            continue
        key = (sc.identity, sc.version)
        if key in known or key in seen:
            decisions.append({**base, "decision": "duplicate", "why": ["same scene and content version already recorded"]})
            continue
        seen.add(key)
        entry = {
            "source_id": sc.source_id,
            "identity": sc.identity,
            "version": sc.version,
            "acquired_utc": sc.acquired_utc,
            "status": "discovered",
            "historic_case": False,
            "item_id": None,
            "flags": [],
        }
        if sc.identity in by_identity:
            prior = by_identity[sc.identity]
            entry["flags"].append(
                "revised: same acquisition, different product version (reprocessed or another archive's copy) of "
                + ", ".join(p["source_id"] for p in prior)
            )
            if any(p.get("historic_case") for p in prior):
                entry["flags"].append("touches historic case: review before use; case labels unchanged")
            decisions.append({**base, "decision": "revised", "why": entry["flags"][:], "entry": entry})
        elif mark and sc.acquired_utc <= mark:
            entry["flags"].append(f"late: acquired before watermark {mark}")
            decisions.append({**base, "decision": "late", "why": entry["flags"][:], "entry": entry})
        else:
            decisions.append({**base, "decision": "new", "why": [], "entry": entry})
    new_entries = [d["entry"] for d in decisions if "entry" in d]
    merged = sorted(history + new_entries, key=lambda r: (r["acquired_utc"], r["source_id"]))
    counts: dict[str, int] = {}
    for d in decisions:
        counts[d["decision"]] = counts.get(d["decision"], 0) + 1
    return {
        "watermark_before": mark,
        "watermark_after": watermark(merged),
        "counts": counts,
        "decisions": decisions,
        "history": merged,
        "changed": bool(new_entries),
    }


def append_failure(log: Path, record: dict) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    rec = {"utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **record}
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")



def current_history(work: Path, items) -> tuple[list[dict], str | None]:
    """History from the 'observations' pointer, or the V1 seed if no refresh has run yet."""
    from twin import records

    ptr = Path(work) / "pointers" / "observations.json"
    if not ptr.is_file():
        return seed_history(items), None
    run_id = json.loads(ptr.read_text(encoding="utf-8"))["run_id"]
    run_dir = Path(work) / "runs" / run_id
    problems = records.verify_run(run_dir)
    if problems:
        raise RefreshError(f"current history {run_id} fails verification: {problems}")
    return json.loads((run_dir / "observations.json").read_text(encoding="utf-8")), run_id


def apply_refresh(work: Path, case_id: str, plan: dict, candidates_sha256: str, previous_run: str | None,
                  build=None, failure_log: Path | None = None) -> dict:
    """Write the planned history as a new verified D1 run and move the 'observations' pointer.

    build(entries, run) is an optional processing hook for the accepted scenes. Any exception leaves the
    previous history current (the staged run is discarded), is logged, and is re-raised as RefreshError.
    """
    from twin import records

    work = Path(work)
    fp = {"history": plan["history"], "candidates_sha256": candidates_sha256}
    man = {"previous_history_run": previous_run, "watermark_utc": plan["watermark_after"],
           "quality_flags": sorted({f.split(":")[0] for h in plan["history"] for f in h["flags"]})}
    try:
        with records.RunWriter(work, "D1", case_id, "observed", fp, man) as run:
            if not run.existing:
                if build is not None:
                    build([d["entry"] for d in plan["decisions"] if "entry" in d], run)
                run.write_json("observations.json", plan["history"])
                run.write_json("refresh_plan.json", {k: v for k, v in plan.items() if k != "history"})
        ptr = records.set_pointer(work, "observations", run.run_id)
    except Exception as e:  # noqa: BLE001 - every failure must keep the last good state
        if failure_log is not None:
            append_failure(failure_log, {"step": "refresh", "error": f"{type(e).__name__}: {e}",
                                         "kept_state": previous_run})
        raise RefreshError(f"refresh failed; previous history {previous_run} kept: {e}") from e
    return {"run_id": run.run_id, "reused": run.existing is not None, "pointer": ptr}
