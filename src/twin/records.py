"""Run directories: staged write, checksum verification, atomic promote, idempotent re-runs.

Layout (git-ignored):  twin-work/runs/<run_id>/{manifest.json, grid.json, metrics.csv, ...}
                       twin-work/pointers/<name>.json   ("current" state pointer with previous for rollback)
run_id = <ticket>-<first 12 hex of the content fingerprint>. The fingerprint hashes inputs, parameters
and code state, never wall-clock time, so the same inputs re-run produce the same run_id and no duplicate.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from twin import SCHEMA_VERSION
from twin.ingest import sha256

MODES = ("observed", "simulated", "hypothetical", "synthetic")
MEDIA = {".json": "application/json", ".csv": "text/csv", ".geojson": "application/geo+json",
         ".png": "image/png", ".tif": "image/tiff; application=geotiff", ".md": "text/markdown",
         ".html": "text/html", ".svg": "image/svg+xml"}


def canonical_hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def code_state(root: Path) -> dict:
    """Commit and a hash of uncommitted changes to tracked code (src/, scripts/, configs/)."""
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            return None
    commit = (git("rev-parse", "--short", "HEAD") or "").strip() or None
    diff = git("diff", "HEAD", "--", "src", "scripts", "configs")
    untracked = git("ls-files", "--others", "--exclude-standard", "src", "scripts", "configs") or ""
    blob = (diff or "") + "".join(sha256(root / p) for p in untracked.split() if (root / p).is_file())
    return {"code_commit": commit,
            "dirty_diff_hash": hashlib.sha256(blob.encode()).hexdigest()[:16] if blob else None,
            "dirty_reason": None if blob else "clean working tree for src/scripts/configs"}


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or (list(rows[0]) if rows else [])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


class RunWriter:
    """Usage: with RunWriter(work, 'A1', case, 'observed', fp_inputs) as run: run.write_json(...)."""

    def __init__(self, work_root: Path, ticket: str, case_id: str, mode: str, fingerprint_inputs: dict,
                 extra_manifest: dict | None = None):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        self.work = Path(work_root)
        self.fp = canonical_hash({"schema": SCHEMA_VERSION, "ticket": ticket, "case": case_id, "mode": mode,
                                  **fingerprint_inputs})
        self.run_id = f"{ticket.lower()}-{self.fp[:12]}"
        self.final = self.work / "runs" / self.run_id
        self.stage = self.work / "staging" / f"{self.run_id}.{os.getpid()}"
        self.manifest = {"schema_version": SCHEMA_VERSION, "run_id": self.run_id, "case_id": case_id, "mode": mode,
                         "ticket": ticket, "fingerprint": self.fp, **(extra_manifest or {})}
        self.existing = self._existing()
        self._licences: dict = {}

    def _existing(self):
        m = self.final / "manifest.json"
        if m.is_file():
            data = json.loads(m.read_text(encoding="utf-8"))
            if data.get("fingerprint") == self.fp and verify_run(self.final) == []:
                return data
        return None

    def __enter__(self):
        if self.existing is None:
            if self.stage.exists():
                shutil.rmtree(self.stage)
            self.stage.mkdir(parents=True)
        return self

    @property
    def dir(self) -> Path:
        return self.final if self.existing else self.stage

    def path(self, name: str, licence: str | None = None) -> Path:
        if self.existing:
            raise RuntimeError("run already exists with the same fingerprint; nothing to write")
        p = self.stage / name
        if Path(os.path.normpath(p)).parent != self.stage and self.stage not in Path(os.path.normpath(p)).parents:
            raise ValueError("asset path escapes run directory")
        p.parent.mkdir(parents=True, exist_ok=True)
        if licence:
            self._licences[name] = licence
        return p

    def write_json(self, name: str, obj, licence: str | None = None) -> Path:
        p = self.path(name, licence)
        p.write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")
        return p

    def write_csv(self, name: str, rows: list[dict], fields=None, licence: str | None = None) -> Path:
        p = self.path(name, licence)
        write_csv(p, rows, fields)
        return p

    def __exit__(self, exc_type, exc, tb):
        if self.existing is not None:
            return False
        if exc_type is not None:
            shutil.rmtree(self.stage, ignore_errors=True)   # failed run leaves nothing half-written
            return False
        assets = []
        for p in sorted(self.stage.rglob("*")):
            if p.is_file() and p.name != "manifest.json":
                rel = p.relative_to(self.stage).as_posix()
                assets.append({"path": rel, "media_type": MEDIA.get(p.suffix, "application/octet-stream"),
                               "licence": self._licences.get(rel, "derived; see manifest sources"),
                               "sha256": sha256(p)})
        self.manifest["built_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.manifest["assets"] = assets
        (self.stage / "manifest.json").write_text(json.dumps(self.manifest, indent=2, default=str) + "\n",
                                                  encoding="utf-8")
        problems = verify_run(self.stage)
        if problems:
            shutil.rmtree(self.stage, ignore_errors=True)
            raise RuntimeError(f"staged run failed verification: {problems}")
        self.final.parent.mkdir(parents=True, exist_ok=True)
        if self.final.exists():          # stale or corrupt earlier copy with the same id: keep it aside
            self.final.rename(self.final.with_name(self.final.name + ".bad-" + self.manifest["built_at"].replace(":", "")))
        os.replace(self.stage, self.final)
        return False


def verify_run(run_dir: Path) -> list[str]:
    """Return a list of problems (empty = OK): manifest present, every asset present with matching SHA-256,
    no asset path outside the run directory, no undeclared files."""
    problems = []
    m = run_dir / "manifest.json"
    if not m.is_file():
        return ["manifest.json missing"]
    data = json.loads(m.read_text(encoding="utf-8"))
    for key in ("schema_version", "run_id", "mode", "assets"):
        if key not in data:
            problems.append(f"manifest key missing: {key}")
    declared = set()
    for a in data.get("assets", []):
        rel = a["path"]
        target = Path(os.path.normpath(run_dir / rel))
        if run_dir.resolve() not in target.resolve().parents:
            problems.append(f"asset outside run: {rel}")
            continue
        declared.add(rel)
        if not target.is_file():
            problems.append(f"asset missing: {rel}")
        elif sha256(target) != a["sha256"]:
            problems.append(f"checksum mismatch: {rel}")
    for p in run_dir.rglob("*"):
        if p.is_file() and p.name != "manifest.json" and p.relative_to(run_dir).as_posix() not in declared:
            problems.append(f"undeclared file: {p.relative_to(run_dir).as_posix()}")
    return problems


def set_pointer(work_root: Path, name: str, run_id: str) -> dict:
    """Atomically point <name> at a verified run; keep the previous target for rollback."""
    run_dir = Path(work_root) / "runs" / run_id
    problems = verify_run(run_dir)
    if problems:
        raise RuntimeError(f"refusing to point {name} at an unverified run: {problems}")
    ptr = Path(work_root) / "pointers" / f"{name}.json"
    ptr.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(ptr.read_text(encoding="utf-8")) if ptr.is_file() else {}
    if old.get("run_id") == run_id:
        return old
    new = {"name": name, "run_id": run_id, "previous": old.get("run_id"),
           "set_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    tmp = ptr.with_suffix(".tmp")
    tmp.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, ptr)
    return new


def rollback_pointer(work_root: Path, name: str) -> dict:
    ptr = Path(work_root) / "pointers" / f"{name}.json"
    cur = json.loads(ptr.read_text(encoding="utf-8"))
    if not cur.get("previous"):
        raise RuntimeError("no previous state to roll back to")
    return set_pointer(work_root, name, cur["previous"])
