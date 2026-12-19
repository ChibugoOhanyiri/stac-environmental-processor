"""C1 solver feasibility: synthetic ANUGA checks (no real Lekki terrain).

SYNTHETIC ONLY. These cases test whether the 2D engine behaves sensibly
(mass balance, drainage, grid sensitivity). They say nothing about real
flooding in Lekki: we have no surveyed terrain, drains or lagoon level.

Run inside the isolated model environment:
    .venv-model/bin/python scripts/c1_solver_checks.py --out docs/twin/evidence/c1_solver_checks.json
Writes a JSON evidence file; exit code 1 if any check fails.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
import warnings
from pathlib import Path

RAIN_MM_H = 36.0  # synthetic storm intensity
RAIN_S = 1800.0  # 30 minutes of rain
L = 200.0  # basin side, metres
TOL = 0.01  # 1 % water-budget tolerance


def _rate(t: float) -> float:
    return RAIN_MM_H / 1000.0 / 3600.0 if t < RAIN_S else 0.0


def run_case(
    name: str, n: int, slope: float, rain: bool, outflow: bool, final: float,
    stage_rise_m: float = 0.0, cfl: float | None = None,
) -> dict:
    import anuga

    t0 = time.time()
    domain = anuga.rectangular_cross_domain(n, n, len1=L, len2=L)
    domain.set_name(name)
    domain.set_store(False)
    if cfl is not None:
        domain.set_CFL(cfl)
    domain.set_quantity("elevation", lambda x, y: slope * (L - x))
    domain.set_quantity("friction", 0.03)
    domain.set_quantity("stage", expression="elevation")
    br = anuga.Reflective_boundary(domain)
    right = anuga.Transmissive_n_momentum_zero_t_momentum_set_stage_boundary(
        domain, function=lambda t: stage_rise_m * min(t / final, 1.0)
    ) if outflow else br
    domain.set_boundary({"left": br, "right": right, "top": br, "bottom": br})
    if rain:
        anuga.Rate_operator(domain, rate=_rate)
    for _ in domain.evolve(yieldstep=final / 6, finaltime=final):
        pass
    rain_in = (RAIN_MM_H / 1000.0) * (min(final, RAIN_S) / 3600.0) * L * L if rain else 0.0
    stored = float(domain.get_water_volume())
    boundary = float(domain.get_boundary_flux_integral())  # +in / -out
    depth = domain.quantities["stage"].centroid_values - domain.quantities["elevation"].centroid_values
    residual = rain_in + boundary - stored
    return {
        "case": name,
        "cells": int(len(depth)),
        "slope": slope,
        "rain_in_m3": round(rain_in, 4),
        "stored_m3": round(stored, 4),
        "boundary_net_m3": round(boundary, 4),
        "budget_residual_m3": round(residual, 6),
        "budget_residual_frac": round(abs(residual) / rain_in, 8) if rain_in else None,
        "max_depth_m": round(float(depth.max()), 6),
        "cfl": float(domain.get_CFL()),
        "downstream_stage_rise_m": stage_rise_m,
        "runtime_s": round(time.time() - t0, 1),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=12, help="cells per side for the coarse grid")
    a = ap.parse_args(argv)
    warnings.filterwarnings("ignore")
    import anuga

    final = 3600.0
    cases = {
        "dry": run_case("dry", a.n, 0.0, rain=False, outflow=False, final=600.0),
        "flat_closed": run_case("flat_closed", a.n, 0.0, rain=True, outflow=False, final=final),
        "slope_outflow": run_case("slope_outflow", a.n, 0.005, rain=True, outflow=True, final=final),
        "slope_outflow_fine": run_case("slope_outflow_fine", 2 * a.n, 0.005, rain=True, outflow=True, final=final),
        "slope_outflow_half_cfl": run_case("slope_outflow_half_cfl", a.n, 0.005, rain=True, outflow=True, final=final, cfl=0.5),
        "slope_stage_rise": run_case("slope_stage_rise", a.n, 0.005, rain=True, outflow=True, final=final, stage_rise_m=0.3),
    }
    c, f = cases["slope_outflow"], cases["slope_outflow_fine"]
    out_c, out_f = -c["boundary_net_m3"], -f["boundary_net_m3"]
    grid_diff = abs(out_c - out_f) / max(out_f, 1e-9)
    h, r = cases["slope_outflow_half_cfl"], cases["slope_stage_rise"]
    dt_diff = abs(out_c - (-h["boundary_net_m3"])) / max(out_c, 1e-9)
    checks = [
        ("dry basin stays dry", cases["dry"]["max_depth_m"] < 1e-9),
        ("closed flat basin stores all rain (<1%)", cases["flat_closed"]["budget_residual_frac"] < TOL),
        ("closed flat basin depth = 18 mm", abs(cases["flat_closed"]["max_depth_m"] - 0.018) < 1e-4),
        ("sloped basin drains (outflow > 0)", out_c > 0),
        ("sloped basin water budget closes (<1%)", c["budget_residual_frac"] < TOL),
        ("fine grid water budget closes (<1%)", f["budget_residual_frac"] < TOL),
        ("coarse vs fine outflow within 10%", grid_diff < 0.10),
        ("half time step (CFL 0.5) outflow within 2%", dt_diff < 0.02),
        ("downstream stage rise: budget closes (<1%)", r["budget_residual_frac"] < TOL),
        ("downstream stage rise holds back more water", r["stored_m3"] > c["stored_m3"]),
    ]
    report = {
        "label": "SYNTHETIC solver checks, not a Lekki flood simulation",
        "engine": f"anuga {anuga.__version__}",
        "python": platform.python_version(),
        "storm": {"intensity_mm_h": RAIN_MM_H, "duration_s": RAIN_S, "basin_m": [L, L]},
        "cases": cases,
        "outflow_coarse_m3": round(out_c, 3),
        "outflow_fine_m3": round(out_f, 3),
        "grid_outflow_diff_frac": round(grid_diff, 4),
        "half_cfl_outflow_diff_frac": round(dt_diff, 4),
        "checks": [{"check": n, "pass": bool(p)} for n, p in checks],
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for n, p in checks:
        print(("PASS " if p else "FAIL ") + n)
    print(f"outflow coarse {out_c:.1f} m3, fine {out_f:.1f} m3, diff {grid_diff:.1%}")
    return 0 if all(p for _, p in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
