"""C2: HYPOTHETICAL rain scenarios on the Lekki square with ANUGA (model environment only).

HYPOTHETICAL. Not a reconstruction of 30 June 2026 and not street depths:
- ground = Copernicus GLO-30 *surface* model (roofs and trees included, vertical error up to ~4 m),
  averaged to the model cell;
- no drains, no infiltration (all rain becomes runoff: a worst-case simplification);
- lagoon/sea level at the square's edge is an assumed number, not a measurement.
What it can show: where water would tend to collect on this surface under a named storm, and how much
that answer moves when the assumptions move.

Run (after `scripts/twin.py c2-inputs --cell 50`):
    .venv-model/bin/python scripts/c2_hypothetical.py --inputs twin-work/c2/inputs_50m.npz --out twin-work/c2/s1 \
        --rain-mm 100 --hours 6 --edge-stage 0.0 --manning 0.03
Writes peak_depth.npy, depth_slices.npz, ledger.json; exit 1 if the water budget does not close within 1%.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
import warnings
from pathlib import Path

import numpy as np


def cell_means(values, cx, cy, cell, ny, nx):
    """Average triangle-centroid values into the model raster (row 0 = north)."""
    col = np.clip((cx // cell).astype(int), 0, nx - 1)
    row = np.clip(ny - 1 - (cy // cell).astype(int), 0, ny - 1)
    s = np.zeros((ny, nx))
    n = np.zeros((ny, nx))
    np.add.at(s, (row, col), values)
    np.add.at(n, (row, col), 1)
    return s / np.maximum(n, 1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scenario", default="S1")
    ap.add_argument("--rain-mm", type=float, default=100.0)
    ap.add_argument("--hours", type=float, default=6.0, help="rain duration (uniform intensity)")
    ap.add_argument("--after-hours", type=float, default=2.0, help="simulated time after the rain stops")
    ap.add_argument("--edge-stage", type=float, default=0.0, help="assumed water level at the square's edge, m EGM2008")
    ap.add_argument("--manning", type=float, default=0.03)
    ap.add_argument("--slice-minutes", type=float, default=30.0)
    a = ap.parse_args(argv)
    warnings.filterwarnings("ignore")
    import anuga

    inp = np.load(a.inputs)
    dem, water, cell = inp["dem"], inp["water"], float(inp["cell"])
    ny, nx = dem.shape
    L, H = nx * cell, ny * cell
    t_start = time.time()
    domain = anuga.rectangular_cross_domain(nx, ny, len1=L, len2=H)
    domain.set_name(a.scenario)
    domain.set_store(False)
    domain.set_minimum_storable_height(0.001)

    def elev(x, y):
        c = np.clip((x // cell).astype(int), 0, nx - 1)
        r = np.clip(ny - 1 - (y // cell).astype(int), 0, ny - 1)
        return dem[r, c]

    def is_water(x, y):
        c = np.clip((x // cell).astype(int), 0, nx - 1)
        r = np.clip(ny - 1 - (y // cell).astype(int), 0, ny - 1)
        return water[r, c]

    domain.set_quantity("elevation", elev, location="centroids")
    domain.set_quantity("friction", a.manning)
    domain.set_quantity("stage", lambda x, y: np.where(is_water(x, y), np.maximum(elev(x, y), a.edge_stage), elev(x, y)), location="centroids")
    edge = anuga.Transmissive_n_momentum_zero_t_momentum_set_stage_boundary(domain, function=lambda t: a.edge_stage)
    domain.set_boundary({"left": edge, "right": edge, "top": edge, "bottom": edge})
    rain_s = a.hours * 3600.0
    rate = a.rain_mm / 1000.0 / rain_s
    anuga.Rate_operator(domain, rate=lambda t: rate if t < rain_s else 0.0)

    cx, cy = domain.centroid_coordinates[:, 0], domain.centroid_coordinates[:, 1]
    initial = float(domain.get_water_volume())
    final_t = rain_s + a.after_hours * 3600.0
    peak = np.zeros(len(cx))
    peak_t = np.zeros(len(cx))
    slices, times = [], []
    yield_s = 600.0
    next_slice = 0.0
    for t in domain.evolve(yieldstep=yield_s, finaltime=final_t):
        d = domain.quantities["stage"].centroid_values - domain.quantities["elevation"].centroid_values
        upd = d > peak
        peak[upd], peak_t[upd] = d[upd], t
        if t + 1e-6 >= next_slice:
            slices.append(cell_means(d, cx, cy, cell, ny, nx).astype("float32"))
            times.append(t)
            next_slice += a.slice_minutes * 60.0
    stored = float(domain.get_water_volume())
    boundary = float(domain.get_boundary_flux_integral())
    rain_in = a.rain_mm / 1000.0 * L * H
    residual = initial + rain_in + boundary - stored
    peak_r = cell_means(peak, cx, cy, cell, ny, nx)
    peak_tr = cell_means(peak_t, cx, cy, cell, ny, nx)
    land = ~water
    a.out.mkdir(parents=True, exist_ok=True)
    np.save(a.out / "peak_depth.npy", peak_r.astype("float32"))
    np.save(a.out / "peak_time_s.npy", peak_tr.astype("float32"))
    np.savez_compressed(a.out / "depth_slices.npz", depth=np.stack(slices), t_s=np.array(times))
    ledger = {
        "label": "HYPOTHETICAL scenario on a surface model; not the 30 June event, not street depths",
        "scenario": a.scenario, "engine": f"anuga {anuga.__version__}", "python": platform.python_version(),
        "inputs": str(a.inputs), "dem_sha256": str(inp["dem_sha256"]), "vertical_datum": str(inp["vertical_datum"]),
        "cell_m": cell, "cells": int(nx * ny), "triangles": int(len(cx)),
        "rain_mm": a.rain_mm, "rain_hours": a.hours, "after_hours": a.after_hours, "edge_stage_m": a.edge_stage, "manning_n": a.manning,
        "infiltration": "none (all rain becomes runoff)", "drains": "none",
        "initial_storage_m3": round(initial, 1), "rain_in_m3": round(rain_in, 1), "boundary_net_m3": round(boundary, 1),
        "final_storage_m3": round(stored, 1), "residual_m3": round(residual, 3),
        "residual_frac_of_supply": round(abs(residual) / (rain_in + max(boundary, 0) + initial), 8),
        "land_cells_peak_ge_0.10m": int(((peak_r >= 0.10) & land).sum()),
        "land_cells_peak_ge_0.30m": int(((peak_r >= 0.30) & land).sum()),
        "land_share_peak_ge_0.10m": round(float(((peak_r >= 0.10) & land).sum() / land.sum()), 4),
        "max_land_peak_m": round(float(peak_r[land].max()), 3),
        "runtime_s": round(time.time() - t_start, 1),
    }
    (a.out / "ledger.json").write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: ledger[k] for k in ("scenario", "cell_m", "rain_in_m3", "boundary_net_m3", "final_storage_m3",
                                             "residual_frac_of_supply", "land_share_peak_ge_0.10m", "max_land_peak_m", "runtime_s")}))
    return 0 if ledger["residual_frac_of_supply"] < 0.01 else 1


if __name__ == "__main__":
    sys.exit(main())
