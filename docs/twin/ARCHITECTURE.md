# Twin architecture

The twin reads the V1 catalogue without changing it, adds ground layers, rain and model runs, and writes every result as a checksummed run. The viewer is a static page built from those runs.

```mermaid
flowchart LR
  subgraph V1["V1 (read-only)"]
    CAT["STAC catalogue<br/>4 Items + label COGs + receipts"]
    JRC["JRC water occurrence"]
  end
  subgraph SRC["Free sources (receipts in docs/twin/sources)"]
    OSM["OpenStreetMap<br/>buildings, roads"]
    OB["Google Open Buildings v3"]
    WP["WorldPop 2026"]
    DEM["Copernicus DEM GLO-30"]
    IM["NASA IMERG rain"]
    S1["Sentinel-1 scene search"]
  end
  subgraph RUNS["twin-work/runs (staged, verified, pointer per step)"]
    A1["A1 inventory<br/>denominators"]
    B1["B1 exposure<br/>buildings, roads"]
    B2["B2 context<br/>population, terrain,<br/>sensitivity, shift"]
    C2["C2 hypothetical<br/>scenarios, ledgers,<br/>radar vs model"]
    D1["D1 observation<br/>history"]
    R1["R1 release bundle<br/>safety scan"]
  end
  subgraph MODEL[".venv-model (isolated)"]
    AN["ANUGA 4.2.0<br/>c1 checks, c2 scenarios"]
  end
  CAT --> A1
  JRC --> A1
  A1 --> B1
  OSM --> B1
  B1 --> B2
  OB --> B2
  WP --> B2
  DEM --> B2
  DEM -->|c2-inputs| AN
  AN -->|c2-export| C2
  A1 --> C2
  S1 --> D1
  CAT --> D1
  B2 --> WEB["web/twin<br/>viewer + report"]
  C2 --> WEB
  IM --> WEB
  OB --> WEB
  WEB --> R1
```

## Rules that hold everywhere
- **Read-only V1.** `scripts/twin.py audit` hashes 68 V1 files; any change fails.
- **Runs are content-addressed.** run ID = step + first 12 characters of a hash of inputs, settings and code. The same inputs give the same run, so nothing is duplicated.
- **Write, check, then switch.** Each run is written to `twin-work/staging/`, every file's SHA-256 is checked, and only then is it moved into `twin-work/runs/` and a pointer (`twin-work/pointers/<step>.json`) updated. The previous pointer is kept for rollback.
- **Modes are labelled.** Every run manifest says `observed`, `hypothetical` or `synthetic`. The viewer shows the radar morning and the model hour as separate times.
- **Heavy tools stay apart.** ANUGA runs in `.venv-model`; data passes in and out as plain NumPy files.

## Commands
| Step | Command | Environment | Network |
|---|---|---|---|
| Check V1 | `scripts/twin.py audit` | `.venv` | no |
| A1 | `scripts/twin.py inventory` | `.venv` | no |
| B1 | `scripts/twin.py exposure` | `.venv` | no (OSM extract cached) |
| B2 | `scripts/twin.py context` | `.venv` | no (sources cached) |
| C1 | `scripts/c1_solver_checks.py --out docs/twin/evidence/c1_solver_checks.json` | `.venv-model` | no |
| C2 | `scripts/twin.py c2-inputs`, then `scripts/c2_hypothetical.py ...`, then `scripts/twin.py c2-export` | both | no |
| D1 | `scripts/twin.py refresh --candidates FILE` | `.venv` | no |
| Viewer | `scripts/twin.py web` | `.venv` | no |
| Release | `scripts/twin.py bundle` | `.venv` | no |
