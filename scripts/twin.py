"""Lekki twin command line (thin wrapper; logic lives in src/twin/).

  .venv/bin/python scripts/twin.py audit                      # V1 files unchanged? tests' inputs present?
  .venv/bin/python scripts/twin.py inventory                  # A1: read Items, reconcile counts, denominators
  .venv/bin/python scripts/twin.py exposure                   # B1: buildings/roads overlapping radar brightening
  .venv/bin/python scripts/twin.py context                    # B2: population, terrain, sensitivity, gaps
  .venv/bin/python scripts/twin.py web                        # B3: viewer data -> web/twin/data
  .venv/bin/python scripts/twin.py bundle                     # B4: scan web/ + staged release copy
  .venv/bin/python scripts/twin.py refresh --candidates FILE [--dry-run]  # D1: record new radar scenes
  .venv/bin/python scripts/twin.py verify --run RUN_ID        # checksums and declared files of a run
All commands are offline unless stated. Exit 0 = success, 1 = validation failed, 2 = usage/missing input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from twin import accounting, ingest, records, timeutil  # noqa: E402


def load_config(path: str) -> dict:
    p = (ROOT / path) if not Path(path).is_absolute() else Path(path)
    if not p.is_file():
        raise SystemExit(f"config not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def cmd_audit(args) -> int:
    cfg = load_config(args.config)
    base = json.loads((ROOT / cfg["baseline_hashes"]).read_text(encoding="utf-8"))
    changed = [f for f, h in base["files"].items() if not (ROOT / f).is_file() or ingest.content_hash(ROOT / f) != h]
    print(f"V1 tracked files checked: {len(base['files'])}; changed or missing: {len(changed)}")
    for f in changed:
        print("  CHANGED", f)
    items = ingest.load_items(ROOT, cfg["collection"])
    print(f"Catalogue items: {len(items)}")
    jrc = ROOT / (cfg["jrc_occurrence"] if (ROOT / cfg["jrc_occurrence"]).is_file() else cfg["jrc_occurrence_copy"])
    print(f"JRC occurrence (local, for land denominator): {'present' if jrc.is_file() else 'MISSING'}")
    print("outputs/ is a symlink:", (ROOT / "outputs").is_symlink())
    return 1 if changed else 0


def _expected_label_hash(cfg, item):
    base = json.loads((ROOT / cfg["baseline_hashes"]).read_text(encoding="utf-8"))["files"]
    return base.get(item.labels_path.relative_to(ROOT).as_posix())


def build_inventory(cfg: dict) -> tuple[list[dict], list[dict], dict, list]:
    items = ingest.load_items(ROOT, cfg["collection"])
    by_id = {i.item_id: i for i in items}
    for needed in [cfg["event_item"], *cfg["control_items"]]:
        if needed not in by_id:
            raise ingest.TwinInputError(f"configured item not in catalogue: {needed}")
    jrc_item = by_id[cfg["jrc_receipt_item"]]
    jrc_rel = cfg["jrc_occurrence"]
    jrc_sha = next((o["sha256"] for o in jrc_item.receipt.get("outputs", []) if o["file"] == jrc_rel), None)
    jrc_path = ROOT / jrc_rel if (ROOT / jrc_rel).is_file() else ROOT / cfg["jrc_occurrence_copy"]
    try:
        occ = ingest.read_occurrence(jrc_path, jrc_item, jrc_sha)
        occ_note = f"verified against receipt {jrc_item.run_id}"
    except ingest.TwinInputError as e:
        occ, occ_note = None, f"unavailable: {e}"
    inventory, metrics, arrays = [], [], {}
    ref = items[0]
    gap_px = round(cfg["split"]["gap_m"] / abs(ref.transform[0]))
    zones = accounting.zone_masks(ref.shape, gap_px, cfg["split"]["practice_side"])
    for it in items:
        arr = ingest.read_labels(it, _expected_label_hash(cfg, it))
        counts = ingest.reconcile(it, arr)
        if it.transform != ref.transform or it.shape != ref.shape or it.epsg != ref.epsg:
            raise ingest.TwinInputError(f"{it.item_id} is on a different grid from {ref.item_id}")
        rw = it.reference_window
        ref_status = timeutil.check_reference_window(it.datetime_utc, rw["start"], rw["end"], cfg["reference_mode"])
        acc = accounting.zone_accounting(arr, occ, zones, it.pixel_area_m2)
        metrics += accounting.metric_rows("", "radar labels (observed)", it.datetime_utc, acc)
        arrays[it.item_id] = arr
        inventory.append({
            "item_id": it.item_id, "role": it.role, "observed_at_utc": it.datetime_utc,
            "observed_at_wat": timeutil.to_wat(it.datetime_utc), "mode": "observed",
            "reference_window": rw, "reference_vs_event": ref_status,
            "source_item_ids": it.input_image_ids, "v1_run_id": it.run_id,
            "labels": it.labels_path.relative_to(ROOT).as_posix(), "labels_sha256": ingest.sha256(it.labels_path),
            "receipt": it.receipt_path.relative_to(ROOT).as_posix(), "class_counts": counts,
            "counts_reconciled_with_item": True, "accounting": acc})
    grid = {"epsg": ref.epsg, "transform": list(ref.transform), "height": ref.shape[0], "width": ref.shape[1],
            "pixel_area_m2": ref.pixel_area_m2, "units": "metre",
            "extent": [ref.transform[2], ref.transform[5] + ref.transform[4] * ref.shape[0],
                       ref.transform[2] + ref.transform[0] * ref.shape[1], ref.transform[5]],
            "vertical_datum": None, "vertical_datum_reason": "2D label grid; no heights",
            "native_source_resolution_m": 10, "resampling": "V1 Earth Engine export at 10 m (see receipts)",
            "valid_mask_id": "labels != 255", "land_mask_id": f"JRC GSW 1.4 occurrence == 0 ({occ_note})",
            "split": {"gap_px": gap_px, **cfg["split"]}}
    return inventory, metrics, grid, [items, arrays, occ, zones]


def cmd_inventory(args) -> int:
    cfg = load_config(args.config)
    try:
        inventory, metrics, grid, _ = build_inventory(cfg)
    except ingest.TwinInputError as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    fp = {"labels": {i["item_id"]: i["labels_sha256"] for i in inventory}, "config": cfg,
          **records.code_state(ROOT)}
    man = {"source_item_ids": [i["item_id"] for i in inventory], "observed_at": [i["observed_at_utc"] for i in inventory],
           "grid_id": "lekki5km-32631-10m", **records.code_state(ROOT), "config_hash": records.canonical_hash(cfg),
           "solver_version": None, "solver_version_reason": "no model in this run", "scenario_id": None,
           "scenario_id_reason": "observation inventory", "quality_flags": []}
    with records.RunWriter(ROOT / cfg["work_dir"], "A1", cfg["case_id"], "observed", fp, man) as run:
        if run.existing:
            print(f"Same inputs already recorded: {run.run_id} (no duplicate written)")
        else:
            for m in metrics:
                m["run_id"] = run.run_id
            run.write_json("inventory.json", inventory)
            run.write_json("grid.json", grid)
            run.write_csv("metrics.csv", metrics)
    records.set_pointer(ROOT / cfg["work_dir"], "a1", run.run_id)
    print(f"Run {run.run_id} -> {run.final.relative_to(ROOT)}")
    print(f"{'item':36} {'observed (WAT)':20} {'brightening':>11} {'/all px':>8} {'/obs land':>9}  reference")
    for i in inventory:
        w = i["accounting"][0]
        nb = w["n:land got louder"]
        land = w["observed_land"]
        print(f"{i['item_id']:36} {i['observed_at_wat']:20} {nb:>11} {nb / w['all_pixels']:>8.2%} "
              f"{(f'{nb / land:.2%}' if land else 'unavailable'):>11}  {i['reference_vs_event']}")
    return 0


def load_osm(cfg: dict, epsg: int):
    from twin import exposure
    rec = json.loads((ROOT / cfg["osm_receipt"]).read_text(encoding="utf-8"))
    raw = ROOT / rec["local_path"]
    if not raw.is_file():
        raise ingest.TwinInputError(f"OSM extract missing: {raw} (run scripts/fetch_osm.py)")
    if ingest.sha256(raw) != rec["sha256"]:
        raise ingest.TwinInputError(f"OSM extract checksum differs from its receipt: {raw}")
    feats, log = exposure.osm_elements_to_features(json.loads(raw.read_bytes())["elements"], epsg)
    return rec, feats, log


def cmd_exposure(args) -> int:
    """B1: buildings and roads overlapping radar brightening, per Item, with denominators and examples."""
    from twin import exposure, svgcrop
    cfg = load_config(args.config)
    try:
        inventory, _, grid, (items, arrays, occ, zones) = build_inventory(cfg)
        rec, feats, repair_log = load_osm(cfg, grid["epsg"])
    except ingest.TwinInputError as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    vehicle = set(cfg["road_classes_vehicle"])
    buildings = [f for f in feats if f.kind == "building"]
    roads = [f for f in feats if f.kind == "road" and f.tags.get("highway") in vehicle]
    other_paths = [f for f in feats if f.kind == "road" and f.tags.get("highway") not in vehicle]
    facilities = [f for f in feats if f.kind == "facility"]
    window = exposure.window_polygon(items[0].shape, items[0].transform)
    thr = cfg["building_overlap_threshold"]
    fp = {"labels": {i["item_id"]: i["labels_sha256"] for i in inventory}, "osm": rec["sha256"],
          "config": cfg, **records.code_state(ROOT)}
    man = {"source_item_ids": [i["item_id"] for i in inventory] + [rec["source_id"]],
           "observed_at": [i["observed_at_utc"] for i in inventory], "grid_id": "lekki5km-32631-10m",
           **records.code_state(ROOT), "config_hash": records.canonical_hash(cfg), "solver_version": None,
           "solver_version_reason": "no model in this run", "scenario_id": None,
           "scenario_id_reason": "observation screening",
           "quality_flags": [f"OSM extract dated {rec['osm_database_timestamp_utc']} is AFTER the radar dates: "
                             "contemporary screening of today's mapped features, not the 2026-06 built environment",
                             "OSM completeness in this area not independently assessed (B2)"]}
    summary, metric, bld_rows, cls_rows, examples = [], [], [], [], {}
    for it in items:
        arr = arrays[it.item_id]
        signal = exposure.cells_to_polygon(arr == ingest.LAND_LOUDER, it.transform)
        unobserved = exposure.cells_to_polygon(arr == ingest.NOT_OBSERVED, it.transform)
        rows, bs = exposure.building_overlap(buildings, signal, window, thr)
        rs = exposure.road_overlap(roads, signal, window)
        fs_rows, fs = exposure.facility_overlap(facilities, signal, window)
        summary.append({"item_id": it.item_id, "role": it.role, "observed_at_utc": it.datetime_utc,
                        "signal_m2": signal.area, "window_m2": window.area, "unobserved_m2": unobserved.area,
                        **bs, **rs, **{f"facility_{k}": v for k, v in fs.items()}})
        for r in rows:
            if r["overlap_m2"] > 0:
                bld_rows.append({"item_id": it.item_id, **r})
        for c in exposure.road_overlap_by_class(roads, signal, window):
            cls_rows.append({"item_id": it.item_id, **c})
        d = it.datetime_utc
        for name, num, den, unit, method in [
            ("buildings overlapping radar brightening", bs["buildings_overlapping"], bs["buildings_in_window"],
             "count", "unique OSM building IDs with intersect area > 0 / buildings with area in window"),
            (f"buildings with >= {int(thr * 100)}% footprint in radar brightening",
             bs[f"buildings_overlap_ge_{int(thr * 100)}pct"], bs["buildings_in_window"], "count", "sensitivity"),
            ("building footprint area in radar brightening", bs["overlap_m2_total"], bs["footprint_m2_total"], "m2",
             "sum of intersect areas / total footprint area in window"),
            ("vehicle road length aligned with radar brightening", rs["surface_m_in_signal"],
             rs["surface_m_in_window"], "m", "dissolved centrelines, bridges/tunnels excluded"),
            ("bridge/tunnel road length aligned with radar brightening", rs["bridge_or_tunnel_m_in_signal"],
             rs["bridge_or_tunnel_m_in_window"], "m", "reported separately: radar sees the deck")]:
            metric.append({"run_id": "", "layer": "radar brightening x OSM", "date_utc": d, "zone_id": "whole",
                           "metric": name, "value": repr(num), "unit": unit, "numerator": num, "denominator": den,
                           "method": method, "coverage_fraction": repr(1 - unobserved.area / window.area),
                           "lower": "", "upper": "", "quality_flag": "contemporary OSM; completeness unassessed"})
        examples[it.item_id] = (signal, rows)
    # First demonstration: one building fully inside the window with the largest overlap on the event date.
    ev = cfg["event_item"]
    ev_rows = [r for r in examples[ev][1] if r["overlap_m2"] > 0 and not r["partial_window"]]
    pick = max(ev_rows, key=lambda r: (r["overlap_fraction"], r["overlap_m2"])) if ev_rows else None
    demo = {}
    if pick:
        b = {f.fid: f for f in exposure.merge_parts(buildings)[0]}[pick["feature_id"]]
        cx, cy = b.geom.centroid.x, b.geom.centroid.y
        near = [(f.fid, f.geom) for f in buildings if f.geom.distance(b.geom) < 120]
        demo = {"feature_id": pick["feature_id"], "osm_url": "https://www.openstreetmap.org/" + pick["feature_id"][4:],
                "centroid_lonlat": exposure.to_lonlat(b.geom.centroid, grid["epsg"])["coordinates"],
                "footprint_m2": b.geom.area, "by_item": {}}
        for it in items:
            row = next((r for r in examples[it.item_id][1] if r["feature_id"] == pick["feature_id"]), None)
            demo["by_item"][it.item_id] = {"observed_at_wat": timeutil.to_wat(it.datetime_utc),
                                           "overlap_m2": row["overlap_m2"], "overlap_fraction": row["overlap_fraction"]}
    with records.RunWriter(ROOT / cfg["work_dir"], "B1", cfg["case_id"], "observed", fp, man) as run:
        if run.existing:
            print(f"Same inputs already recorded: {run.run_id} (no duplicate written)")
        else:
            for m in metric:
                m["run_id"] = run.run_id
            run.write_csv("exposure_summary.csv", summary)
            run.write_csv("metrics.csv", metric)
            run.write_csv("buildings_overlapping.csv", bld_rows, licence="ODbL 1.0 derived; © OpenStreetMap contributors")
            run.write_csv("roads_by_class.csv", cls_rows, licence="ODbL 1.0 derived; © OpenStreetMap contributors")
            run.write_json("osm_repair_log.json", {"repairs": repair_log, "excluded_paths_footways": len(other_paths),
                                                   "facilities_found": len(facilities)})
            run.write_json("demo_building.json", demo, licence="ODbL 1.0 derived; © OpenStreetMap contributors")
            if pick:
                for it in items:
                    svg = svgcrop.crop_svg(arrays[it.item_id], it.transform, (cx, cy), 60, near,
                                           f"{it.item_id} · {timeutil.to_wat(it.datetime_utc)} · "
                                           f"{pick['feature_id']} (red) · © OSM contributors",
                                           highlight_id=pick["feature_id"])
                    (run.path(f"crops/{it.item_id}.svg")).write_text(svg, encoding="utf-8")
    records.set_pointer(ROOT / cfg["work_dir"], "b1", run.run_id)
    print(f"Run {run.run_id} -> {run.final.relative_to(ROOT)}")
    print(f"OSM {rec['source_id']}: {len(buildings)} building records, {len(roads)} vehicle road segments, "
          f"{len(facilities)} facilities; repairs logged: {len(repair_log)}")
    print(f"{'item':34} {'bldgs hit':>9} {'>=25%':>6} {'of':>6} {'overlap m2':>11} {'road m':>8} {'of m':>8}")
    for s in summary:
        print(f"{s['item_id']:34} {s['buildings_overlapping']:>9} {s['buildings_overlap_ge_25pct']:>6} "
              f"{s['buildings_in_window']:>6} {s['overlap_m2_total']:>11.0f} {s['surface_m_in_signal']:>8.0f} "
              f"{s['surface_m_in_window']:>8.0f}")
    if demo:
        print("Demo building", demo["feature_id"], json.dumps(demo["by_item"], indent=1))
    return 0


def _source(cfg: dict, key: str) -> tuple[dict, Path]:
    rec = json.loads((ROOT / cfg["sources"][key]).read_text(encoding="utf-8"))
    path = ROOT / (rec.get("polygons", {}).get("local_path") or rec["local_path"])
    want = rec.get("polygons", {}).get("sha256") or rec["sha256"]
    if not path.is_file():
        raise ingest.TwinInputError(f"{key} missing: {path} (see docs/twin/RUNBOOK.md to fetch it)")
    if ingest.sha256(path) != want:
        raise ingest.TwinInputError(f"{key} checksum differs from its receipt: {path}")
    return rec, path


def load_open_buildings(cfg: dict, epsg: int):
    from shapely.geometry import shape as to_shape
    from twin import exposure
    rec, path = _source(cfg, "open_buildings")
    feats = []
    for f in json.loads(path.read_bytes())["features"]:
        g = to_shape(exposure.to_projected(f["geometry"], epsg))
        feats.append(exposure.Feature("ob:" + f["properties"]["full_plus_code"], "building", g,
                                      {"confidence": f["properties"]["confidence"]}))
    return rec, feats


def cmd_context(args) -> int:
    """B2: population, terrain/slope, second building source, sensitivity and shift tests, data gaps."""
    import numpy as np
    import shapely
    from shapely.ops import unary_union
    from twin import context, exposure, sensitivity
    cfg = load_config(args.config)
    try:
        inventory, _, grid, (items, arrays, occ, zones) = build_inventory(cfg)
        osm_rec, feats, _ = load_osm(cfg, grid["epsg"])
        ob_rec, ob_feats = load_open_buildings(cfg, grid["epsg"])
        pop_rec, pop_path = _source(cfg, "worldpop")
        dem_rec, dem_path = _source(cfg, "dem")
    except ingest.TwinInputError as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    if occ is None:
        print("INPUT ERROR: JRC occurrence needed for land denominators", file=sys.stderr)
        return 1
    epsg = grid["epsg"]
    by_id = {i.item_id: i for i in items}
    focus = [cfg["event_item"], *cfg["control_items"]]
    window = exposure.window_polygon(items[0].shape, items[0].transform)
    test_poly = exposure.cells_to_polygon(zones["test (east)"], items[0].transform)
    vehicle = set(cfg["road_classes_vehicle"])
    osm_b = [f for f in feats if f.kind == "building"]
    roads = [f for f in feats if f.kind == "road" and f.tags.get("highway") in vehicle]
    facilities = [f for f in feats if f.kind == "facility"]
    road_net = unary_union([r.geom for r in roads if r.tags.get("bridge", "no") in ("no", "")
                            and r.tags.get("tunnel", "no") in ("no", "")]).intersection(window)

    def prepared(blds):
        merged, _ = exposure.merge_parts(blds)
        g = np.array([shapely.make_valid(f.geom).intersection(window) for f in merged], dtype=object)
        g = g[shapely.area(g) > 0]
        return shapely.STRtree(g), g
    trees = {"osm": prepared(osm_b), "open_buildings": prepared(ob_feats)}
    land_all = (occ == 0)

    # 1. Two building sources + population, per Item (catalogue labels).
    per_item, pop_rows = [], []
    for iid in [i.item_id for i in items]:
        it, arr = by_id[iid], arrays[iid]
        signal = exposure.cells_to_polygon(arr == ingest.LAND_LOUDER, it.transform)
        row = {"item_id": iid, "observed_at_utc": it.datetime_utc, "signal_m2": signal.area}
        for src, (tree, geoms) in trees.items():
            n, a = sensitivity.overlap_counts(signal, tree, geoms, window)
            row.update({f"{src}_buildings_in_window": int(geoms.size), f"{src}_footprint_m2": float(shapely.area(geoms).sum()),
                        f"{src}_buildings_overlapping": n, f"{src}_overlap_m2": a})
        per_item.append(row)
        pop = context.population_overlap(pop_path, {"signal": signal, "signal_test_east": signal.intersection(test_poly),
                                                    "test_east": test_poly}, window, epsg)
        pop_rows.append({"item_id": iid, "observed_at_utc": it.datetime_utc, **pop})
    completeness = {"osm_buildings_in_window": per_item[0]["osm_buildings_in_window"],
                    "open_buildings_conf075_in_window": per_item[0]["open_buildings_buildings_in_window"],
                    "osm_footprint_m2": per_item[0]["osm_footprint_m2"],
                    "open_buildings_footprint_m2": per_item[0]["open_buildings_footprint_m2"]}
    completeness["count_ratio_osm_to_ob"] = completeness["osm_buildings_in_window"] / completeness["open_buildings_conf075_in_window"]
    completeness["area_ratio_osm_to_ob"] = completeness["osm_footprint_m2"] / completeness["open_buildings_footprint_m2"]
    completeness["note"] = ("Ratios compare two incomplete, differently dated sources (OSM 2026-12, Open Buildings v3 "
                            "imagery to ~2023). A ratio < 1 means OSM maps fewer buildings than the model detects; "
                            "OSM-based counts are therefore lower bounds of mapped exposure.")

    # 2. Terrain and slope (DSM; association only).
    dem10, slope10, dem30 = context.dem_on_grid(dem_path, epsg, items[0].transform, items[0].shape)
    terrain_rows, slope_rows = [], []
    ev_land = land_all & (arrays[cfg["event_item"]] != ingest.NOT_OBSERVED)
    edges = np.nanquantile(dem10[ev_land], [0, .2, .4, .6, .8, 1.0])
    edges[-1] += 1e-6
    for iid in focus:
        arr = arrays[iid]
        land = land_all & (arr != ingest.NOT_OBSERVED)
        for r in context.binned_share(dem10, arr == ingest.LAND_LOUDER, land, edges):
            terrain_rows.append({"item_id": iid, "variable": "DSM height (m, EGM2008)", **r})
        for r in context.binned_share(slope10, arr == ingest.LAND_LOUDER, land, [0, 1, 2, 4, 8, 90]):
            slope_rows.append({"item_id": iid, "variable": "slope (deg, from 30 m DSM)", **r})
    dem_summary = {"window_min_m": float(np.nanmin(dem10)), "window_median_m": float(np.nanmedian(dem10)),
                   "window_max_m": float(np.nanmax(dem10)), "land_p05_m": float(np.nanpercentile(dem10[ev_land], 5)),
                   "land_p95_m": float(np.nanpercentile(dem10[ev_land], 95)), "nan_cells": int(np.isnan(dem10).sum()),
                   "vertical_datum": "EGM2008", "surface": "DSM (includes buildings and trees)"}

    # 3. Nine-setting sensitivity from source arrays + one-cell shift.
    card = json.loads((ROOT / "configs/case_lekki5km.json").read_text(encoding="utf-8"))
    rules, nd = card["labels"], card["output"]["nodata"]
    aligned = ROOT / "outputs/aligned"
    sens_rows, shift_rows = [], []
    for iid in focus:
        it = by_id[iid]
        case = it.receipt["settings_card"]["case_id"]
        try:
            ev, rf = sensitivity.read_pair(aligned, case)
        except rasterio_errors() as e:
            print(f"INPUT ERROR: raw arrays for {case} unavailable ({e}); sensitivity not run", file=sys.stderr)
            return 1
        base = sensitivity.relabel(ev, rf, occ, rules, nd, rules["smooth_px"], rules["change_db"])
        if not np.array_equal(base, arrays[iid]):
            print(f"INPUT ERROR: relabelling {case} with V1 rules does not reproduce the catalogue labels",
                  file=sys.stderr)
            return 1
        for sp in sensitivity.SMOOTH_PX:
            for cd in sensitivity.CHANGE_DB:
                lab = base if (sp, cd) == (rules["smooth_px"], rules["change_db"]) else \
                    sensitivity.relabel(ev, rf, occ, rules, nd, sp, cd)
                sel = lab == ingest.LAND_LOUDER
                land = land_all & (lab != ingest.NOT_OBSERVED)
                signal = exposure.cells_to_polygon(sel, it.transform)
                row = {"item_id": iid, "smooth_px": sp, "change_db": cd,
                       "is_v1_setting": (sp, cd) == (rules["smooth_px"], rules["change_db"]),
                       "brightening_share_observed_land": int(sel.sum()) / int(land.sum()),
                       "test_east_share_observed_land": int((sel & zones["test (east)"]).sum()) /
                       int((land & zones["test (east)"]).sum()),
                       "vehicle_road_m": road_net.intersection(signal).length}
                for src, (tree, geoms) in trees.items():
                    row[f"{src}_buildings_overlapping"] = sensitivity.overlap_counts(signal, tree, geoms, window)[0]
                sens_rows.append(row)
        signal = exposure.cells_to_polygon(arrays[iid] == ingest.LAND_LOUDER, it.transform)
        for d in ["none", *sensitivity.SHIFTS]:
            s = signal if d == "none" else sensitivity.shifted(signal, d).intersection(window)
            row = {"item_id": iid, "shift": d, "shift_m": 0 if d == "none" else 10, "signal_m2": s.area,
                   "vehicle_road_m": road_net.intersection(s).length}
            for src, (tree, geoms) in trees.items():
                row[f"{src}_buildings_overlapping"] = sensitivity.overlap_counts(s, tree, geoms, window)[0]
            shift_rows.append(row)

    # 4. Facilities (data gap check) and gap report.
    fac_rows, fac_sum = exposure.facility_overlap(facilities, exposure.cells_to_polygon(
        arrays[cfg["event_item"]] == ingest.LAND_LOUDER, items[0].transform), window)
    gaps = data_gap_report(cfg, completeness, fac_sum, dem_summary, pop_rows, pop_rec, osm_rec)
    fp = {"labels": {i["item_id"]: i["labels_sha256"] for i in inventory}, "osm": osm_rec["sha256"],
          "ob": ob_rec["polygons"]["sha256"], "pop": pop_rec["sha256"], "dem": dem_rec["sha256"], "config": cfg,
          **records.code_state(ROOT)}
    man = {"source_item_ids": [i["item_id"] for i in inventory] + [osm_rec["source_id"], ob_rec["source_id"],
                                                                  pop_rec["source_id"], dem_rec["source_id"]],
           "observed_at": [i["observed_at_utc"] for i in inventory], "grid_id": "lekki5km-32631-10m",
           **records.code_state(ROOT), "config_hash": records.canonical_hash(cfg), "solver_version": None,
           "solver_version_reason": "no model in this run", "scenario_id": None, "scenario_id_reason": "context",
           "quality_flags": ["OSM and Open Buildings are contemporary/2023 layers over a June 2026 signal",
                             "WorldPop 2026 is a modelled projection; cell-uniform redistribution",
                             "DSM includes buildings and trees; elevation bins are association only"]}
    with records.RunWriter(ROOT / cfg["work_dir"], "B2", cfg["case_id"], "observed", fp, man) as run:
        if run.existing:
            print(f"Same inputs already recorded: {run.run_id} (no duplicate written)")
        else:
            lic = "derived; OSM ODbL / Open Buildings CC BY 4.0 / WorldPop CC BY 4.0 / Copernicus DEM licence"
            run.write_csv("buildings_two_sources.csv", per_item, licence=lic)
            run.write_csv("population.csv", pop_rows, licence="derived from WorldPop, CC BY 4.0")
            run.write_csv("terrain_bins.csv", terrain_rows, licence="derived from Copernicus DEM")
            run.write_csv("slope_bins.csv", slope_rows, licence="derived from Copernicus DEM")
            run.write_csv("sensitivity.csv", sens_rows, licence=lic)
            run.write_csv("shift_test.csv", shift_rows, licence=lic)
            run.write_csv("facilities.csv", fac_rows or [{"feature_id": "", "type": "", "method": "", "status": "none mapped",
                                                          "overlap_m2": ""}], licence="ODbL 1.0 derived")
            run.write_json("completeness.json", completeness)
            run.write_json("terrain_summary.json", dem_summary)
            (run.path("DATA_GAPS.md")).write_text(gaps, encoding="utf-8")
    records.set_pointer(ROOT / cfg["work_dir"], "b2", run.run_id)
    print(f"Run {run.run_id} -> {run.final.relative_to(ROOT)}")
    print(f"Building completeness: OSM {completeness['osm_buildings_in_window']} vs Open Buildings "
          f"{completeness['open_buildings_conf075_in_window']} (count ratio {completeness['count_ratio_osm_to_ob']:.2f}, "
          f"area ratio {completeness['area_ratio_osm_to_ob']:.2f})")
    for r in per_item:
        print(f"  {r['item_id']:34} OSM {r['osm_buildings_overlapping']:>5}  OpenBldg {r['open_buildings_buildings_overlapping']:>5}")
    for p in pop_rows:
        print(f"  pop {p['item_id']:30} in signal {p['signal']:>9.0f} of window {p['window_total']:>9.0f}")
    ev_s = [r for r in sens_rows if r["item_id"] == cfg["event_item"]]
    print("Sensitivity (event, 9 settings): land share "
          f"{min(r['brightening_share_observed_land'] for r in ev_s):.3f}-{max(r['brightening_share_observed_land'] for r in ev_s):.3f}; "
          f"OSM bldgs {min(r['osm_buildings_overlapping'] for r in ev_s)}-{max(r['osm_buildings_overlapping'] for r in ev_s)}")
    for r in shift_rows:
        if r["item_id"] == cfg["event_item"]:
            print(f"  shift {r['shift']:>5}: OSM bldgs {r['osm_buildings_overlapping']}, road {r['vehicle_road_m']:.0f} m")
    print("DEM:", json.dumps(dem_summary))
    return 0


def rasterio_errors():
    import rasterio
    return (rasterio.errors.RasterioIOError, FileNotFoundError)


def data_gap_report(cfg, completeness, fac_sum, dem_summary, pop_rows, pop_rec, osm_rec) -> str:
    ev = next(p for p in pop_rows if p["item_id"] == cfg["event_item"])
    return f"""# Data gaps for the Lekki exposure screening (generated by `scripts/twin.py context`)

| Layer | Status | What it means for claims |
|---|---|---|
| Buildings (OSM {osm_rec['osm_database_timestamp_utc'][:10]}) | {completeness['osm_buildings_in_window']} in window; {completeness['count_ratio_osm_to_ob']:.0%} of the Open Buildings (conf >= 0.75) count, {completeness['area_ratio_osm_to_ob']:.0%} of its footprint area | OSM counts are lower bounds. Both building layers are reported; neither is dated to June 2026 |
| Roads (OSM) | Present; completeness not independently assessed | Lengths are "mapped centreline aligned with the signal", not impassable roads |
| Schools, clinics, hospitals (OSM) | {fac_sum['facilities_in_window']} mapped in window ({fac_sum['definitive_overlapping']} overlapping, {fac_sum['ambiguous_boundary']} on a boundary) | **Too sparse to report service exposure.** Shown as unavailable, not as zero |
| Population (WorldPop 2026, R2025A, 100 m) | Window total {ev['window_total']:.0f}; {ev['cells_no_estimate_in_window']} touching cells have no estimate | Modelled residents in overlapping cells, assuming even spread per cell; never "people affected" |
| Terrain (Copernicus GLO-30 DSM) | Range {dem_summary['window_min_m']:.1f} to {dem_summary['window_max_m']:.1f} m (EGM2008), {dem_summary['nan_cells']} empty cells | A surface model with roofs and trees, ~30 m, vertical error of metres: **no street-depth claims**. Bare-earth survey needed for hydraulics |
| Drainage network, culverts, outfalls | Not available | Blocks a defensible drainage model (C0 gate) |
| Timed rain gauge series | Not available (IMERG ~10 km only) | Event replay cannot be forced at street scale |
| Lagoon / tidal stage on 30 Jun 2026 | Not available | Downstream boundary unknown; hypothetical scenarios only |
| Independent flood observations with time and place | Not available | No accuracy (IoU/precision/recall) can be computed |
"""


def _pointer_run(cfg: dict, name: str) -> Path:
    ptr = ROOT / cfg["work_dir"] / "pointers" / f"{name}.json"
    if not ptr.is_file():
        raise ingest.TwinInputError(f"no '{name}' run yet: run the {name.upper()} command first")
    run_dir = ROOT / cfg["work_dir"] / "runs" / json.loads(ptr.read_text())["run_id"]
    problems = records.verify_run(run_dir)
    if problems:
        raise ingest.TwinInputError(f"{run_dir.name} failed verification: {problems}")
    return run_dir


def _read_csv(path: Path) -> list[dict]:
    import csv
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _newer_observations(cfg: dict) -> dict:
    """Scenes processed by `process-scene` in the current observation history (labels inside verified D1 runs)."""
    import rasterio
    work = ROOT / cfg["work_dir"]
    ptr = work / "pointers" / "observations.json"
    out = {}
    if not ptr.is_file():
        return out
    run_id = json.loads(ptr.read_text())["run_id"]
    run_dir = work / "runs" / run_id
    if records.verify_run(run_dir):
        raise ingest.TwinInputError(f"observation history {run_id} fails verification")
    seen = set()
    hist = json.loads((run_dir / "observations.json").read_text())
    for h in hist:
        if h.get("status") != "processed" or h.get("historic_case"):
            continue
        # find the D1 run that holds this scene's labels: walk back through previous_history_run
        rid = run_id
        while rid and rid not in seen:
            seen.add(rid)
            d = work / "runs" / rid
            man = json.loads((d / "manifest.json").read_text())
            if (d / "scene_summary.json").is_file():
                sm = json.loads((d / "scene_summary.json").read_text())
                if sm["acquired_utc"] == h["acquired_utc"]:
                    with rasterio.open(d / "labels.tif") as src:
                        lab = src.read(1)
                    out[f"lekki-5km-{h['acquired_utc'][:10]}-newer"] = {"labels": lab, "summary": sm, "run_id": rid}
                    break
            rid = man.get("previous_history_run")
        seen.clear()
    return out


def _share(x: float) -> float:
    """Overlap share rounded for the web, but never rounded down to 0 when the building does touch the signal."""
    return max(round(x, 4), 0.0001) if x > 0 else 0.0


def _rain_48h(acquired_utc: str):
    """IMERG depth (mm) in the 48 h before a pass, from data/context if scripts/fetch_imerg_series.py saved it; else None."""
    import csv
    import datetime as dt
    from twin import forcing
    t = dt.datetime.fromisoformat(acquired_utc.replace("Z", "+00:00")).replace(second=0, microsecond=0)
    end = (t.replace(minute=30) if t.minute <= 30 else t.replace(minute=0) + dt.timedelta(hours=1))
    start = end - dt.timedelta(hours=48)
    f = ROOT / "data/context" / f"imerg_v07_lekki5km_{start:%Y-%m-%d}_{end:%Y-%m-%d}.csv"
    if not f.exists():
        return None
    rows = forcing.validate_series(list(csv.DictReader(open(f, encoding="utf-8"))))
    tot = forcing.window_total(rows, f"{start:%Y-%m-%dT%H:%M:%SZ}", f"{end:%Y-%m-%dT%H:%M:%SZ}", allow_partial=True)
    if tot.get("missing_minutes"):
        return None   # a total with missing half-hours would understate the rain; show "not available" instead
    return round(tot["covered_depth_mm"], 1)


def cmd_web(args) -> int:
    """B3: export reviewed derivatives for web/twin/ from the current A1/B1/B2 runs."""
    import shutil
    import numpy as np
    import shapely
    from twin import exposure, webexport
    cfg = load_config(args.config)
    try:
        runs = {k: _pointer_run(cfg, k) for k in ("a1", "b1", "b2")}
        inventory, _, grid, (items, arrays, occ, zones) = build_inventory(cfg)
        osm_rec, feats, _ = load_osm(cfg, grid["epsg"])
        dem_rec, dem_path = _source(cfg, "dem")
    except ingest.TwinInputError as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    epsg = grid["epsg"]
    out = ROOT / "web/twin/data"
    if out.exists():
        shutil.rmtree(out)
    (out / "downloads").mkdir(parents=True)
    window = exposure.window_polygon(items[0].shape, items[0].transform)
    ids = [i.item_id for i in items]
    newer = _newer_observations(cfg)
    for nid, rec in newer.items():
        arrays[nid] = rec["labels"]
    v1_ids, ids = ids, ids + list(newer)
    signals = {iid: exposure.cells_to_polygon(arrays[iid] == ingest.LAND_LOUDER, items[0].transform) for iid in ids}
    unobs = {iid: exposure.cells_to_polygon(arrays[iid] == ingest.NOT_OBSERVED, items[0].transform) for iid in ids}
    water = exposure.cells_to_polygon(arrays[cfg["event_item"]] == ingest.PERSISTENT_WATER, items[0].transform)
    sizes = {}
    sizes["signals.js"] = webexport.write_js(out / "signals.js", "TWIN_SIGNALS", {
        iid: {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"layer": "radar brightening", "item_id": iid},
             "geometry": webexport.geom_lonlat(signals[iid], epsg)}] + ([
            {"type": "Feature", "properties": {"layer": "unobserved", "item_id": iid},
             "geometry": webexport.geom_lonlat(unobs[iid], epsg)}] if not unobs[iid].is_empty else [])}
        for iid in ids})
    sizes["context.js"] = webexport.write_js(out / "context.js", "TWIN_CONTEXT", {
        "window": webexport.geom_lonlat(window, epsg),
        "persistent_water": webexport.geom_lonlat(water, epsg),
        "test_east": webexport.geom_lonlat(exposure.cells_to_polygon(zones["test (east)"], items[0].transform), epsg)})
    # Buildings: OSM, merged by ID, clipped to window, overlap fraction per date from B1.
    overl = {}
    for r in _read_csv(runs["b1"] / "buildings_overlapping.csv"):
        overl.setdefault(r["feature_id"], {})[r["item_id"]] = float(r["overlap_fraction"])
    merged, _ = exposure.merge_parts([f for f in feats if f.kind == "building"])
    if newer:  # per-building overlap for newer observations (B1 covers only the V1 Items)
        mg = np.array([shapely.make_valid(f.geom).intersection(window) for f in merged], dtype=object)
        for nid in newer:
            fr = webexport.area_fractions(signals[nid], mg)
            for f, v in zip(merged, fr):
                if v > 0:
                    overl.setdefault(f.fid, {})[nid] = float(v)
            newer[nid]["osm_fractions"], newer[nid]["osm_areas"] = fr, shapely.area(mg)
    # Radar presence check (T11): brightest August 2026 VV cell touched by each footprint.
    pc = cfg.get("presence_check")
    vv_ref = vv_t = None
    if pc and (ROOT / pc["reference"]).exists():
        import rasterio
        with rasterio.open(ROOT / pc["reference"]) as src:
            band = list(src.descriptions).index(pc["band"]) + 1 if pc["band"] in src.descriptions else 1
            vv_ref, vv_t = src.read(band).astype("float64"), src.transform
            if src.nodata is not None:
                vv_ref[vv_ref == src.nodata] = np.nan

    dw_ref = dw_t = None
    if pc and pc.get("optical") and (ROOT / pc["optical"]).exists():
        import rasterio
        with rasterio.open(ROOT / pc["optical"]) as src:
            band = list(src.descriptions).index(pc["optical_band"]) + 1
            dw_ref, dw_t = src.read(band).astype("float64"), src.transform
            dw_ref[dw_ref == src.nodata] = np.nan

    def presence(props, geom):
        if vv_ref is None:
            return
        v = webexport.radar_peak([geom], vv_ref, vv_t)[0]
        props["rp"] = None if np.isnan(v) else round(float(v), 1)
        no_radar = bool(not np.isnan(v) and v < pc["threshold_db"])
        no_optical = False
        if dw_ref is not None:
            d = webexport.radar_peak([geom], dw_ref, dw_t)[0]   # same "highest touched cell" rule
            props["dw"] = None if np.isnan(d) else round(float(d), 2)
            no_optical = bool(not np.isnan(d) and d < pc["built_min"])
        props["nr"] = no_radar or no_optical
    bfeats = []
    for f in merged:
        g = shapely.make_valid(f.geom).intersection(window)
        if g.area <= 0:
            continue
        h, hs = webexport.building_height(f.tags)
        props = {"id": f.fid, "type": f.tags.get("building", "yes"), "h": h, "hs": hs,
                 "area_m2": round(g.area, 1), "partial": g.area < f.geom.area - 1e-6}
        props.update({f"o{k}": _share(overl.get(f.fid, {}).get(iid, 0.0)) for k, iid in enumerate(ids)})
        presence(props, g)
        bfeats.append({"type": "Feature", "properties": props, "geometry": webexport.geom_lonlat(g, epsg)})
    sizes["buildings.js"] = webexport.write_js(out / "buildings.js", "TWIN_BUILDINGS",
                                                {"type": "FeatureCollection", "features": bfeats})
    # Second building map fills OSM's gaps for display: Open Buildings footprints not already mapped in OSM.
    n_ob_fill = 0
    try:
        ob_rec, ob_feats = load_open_buildings(cfg, epsg)
    except ingest.TwinInputError:
        ob_feats = []
    if ob_feats:
        ob_geoms = np.array([shapely.make_valid(f.geom).intersection(window) for f in ob_feats], dtype=object)
        osm_geoms = np.array([shapely.make_valid(f.geom) for f in merged], dtype=object)
        keep = (shapely.area(ob_geoms) > 0) & webexport.gap_fill(ob_geoms, osm_geoms)
        ob_keep = [f for f, k in zip(ob_feats, keep) if k]
        og = ob_geoms[keep]
        fr = {iid: webexport.area_fractions(signals[iid], og) for iid in ids}
        ofeats = []
        for n, (f, g) in enumerate(zip(ob_keep, og)):
            props = {"id": f.fid, "src": "ob", "type": "detected", "h": 6.0, "hs": "default 6 m (Open Buildings v3 has no height)",
                     "conf": round(float(f.tags["confidence"]), 2), "area_m2": round(g.area, 1)}
            props.update({f"o{k}": _share(float(fr[iid][n])) for k, iid in enumerate(ids)})
            presence(props, g)
            ofeats.append({"type": "Feature", "properties": props, "geometry": webexport.geom_lonlat(g, epsg)})
        n_ob_fill = len(ofeats)
        sizes["buildings_ob.js"] = webexport.write_js(out / "buildings_ob.js", "TWIN_BUILDINGS_OB",
                                                       {"type": "FeatureCollection", "features": ofeats})
    vehicle = set(cfg["road_classes_vehicle"])
    roads = [f for f in feats if f.kind == "road" and f.tags.get("highway") in vehicle]
    rg = np.array([r.geom.intersection(window) for r in roads], dtype=object)
    keep = shapely.length(rg) > 0
    roads, rg = [r for r, k in zip(roads, keep) if k], rg[keep]
    lens = {iid: webexport.lengths_in(signals[iid], rg) for iid in ids}
    rfeats = []
    for n, (r, g) in enumerate(zip(roads, rg)):
        elevated = r.tags.get("bridge", "no") not in ("no", "") or r.tags.get("tunnel", "no") not in ("no", "")
        props = {"id": r.fid, "name": r.tags.get("name", ""), "class": r.tags.get("highway"),
                 "elevated": elevated, "len_m": round(g.length, 1)}
        props.update({f"m{k}": round(float(lens[iid][n]), 1) for k, iid in enumerate(ids)})
        rfeats.append({"type": "Feature", "properties": props, "geometry": webexport.geom_lonlat(g, epsg)})
    sizes["roads.js"] = webexport.write_js(out / "roads.js", "TWIN_ROADS", {"type": "FeatureCollection", "features": rfeats})
    # Summary with provenance for every displayed number.
    b1 = {r["item_id"]: r for r in _read_csv(runs["b1"] / "exposure_summary.csv")}
    b2 = {r["item_id"]: r for r in _read_csv(runs["b2"] / "buildings_two_sources.csv")}
    pop = {r["item_id"]: r for r in _read_csv(runs["b2"] / "population.csv")}
    sens = _read_csv(runs["b2"] / "sensitivity.csv")
    shift = _read_csv(runs["b2"] / "shift_test.csv")
    inv = {i["item_id"]: i for i in json.loads((runs["a1"] / "inventory.json").read_text())}
    summary_items = []
    for iid in v1_ids:
        acc = {a["zone"]: a for a in inv[iid]["accounting"]}
        srows = [r for r in sens if r["item_id"] == iid]
        hrows = [r for r in shift if r["item_id"] == iid and r["shift"] != "none"]
        summary_items.append({
            "item_id": iid, "role": inv[iid]["role"], "observed_at_utc": inv[iid]["observed_at_utc"],
            "observed_at_wat": inv[iid]["observed_at_wat"], "reference_window": inv[iid]["reference_window"],
            "reference_vs_event": inv[iid]["reference_vs_event"], "source_item_ids": inv[iid]["source_item_ids"],
            "v1_run_id": inv[iid]["v1_run_id"], "accounting": acc,
            "buildings_osm": {k: b1[iid][k] for k in ("buildings_overlapping", "buildings_overlap_ge_25pct",
                                                      "buildings_in_window", "overlap_m2_total", "footprint_m2_total")},
            "buildings_open_buildings": {"overlapping": b2[iid]["open_buildings_buildings_overlapping"],
                                         "in_window": b2[iid]["open_buildings_buildings_in_window"]},
            "roads": {k: b1[iid][k] for k in ("surface_m_in_signal", "surface_m_in_window",
                                              "bridge_or_tunnel_m_in_signal", "bridge_or_tunnel_m_in_window")},
            "population": {"in_signal_cells": pop[iid]["signal"], "window_total": pop[iid]["window_total"]},
            "sensitivity": {"land_share_min": min(float(r["brightening_share_observed_land"]) for r in srows),
                            "land_share_max": max(float(r["brightening_share_observed_land"]) for r in srows),
                            "osm_bldg_min": min(int(r["osm_buildings_overlapping"]) for r in srows),
                            "osm_bldg_max": max(int(r["osm_buildings_overlapping"]) for r in srows),
                            "n_settings": len(srows)} if srows else None,
            "shift": {"osm_bldg_min": min(int(r["osm_buildings_overlapping"]) for r in hrows),
                      "osm_bldg_max": max(int(r["osm_buildings_overlapping"]) for r in hrows)} if hrows else None})
    for nid, rec in newer.items():
        sm, fr, ar = rec["summary"], rec["osm_fractions"], rec["osm_areas"]
        k = ids.index(nid)
        surf = sum(float(r["properties"][f"m{k}"]) for r in rfeats if not r["properties"]["elevated"])
        summary_items.append({
            "item_id": nid, "role": "newer observation", "observed_at_utc": sm["acquired_utc"],
            "observed_at_wat": timeutil.to_wat(sm["acquired_utc"]), "reference_window": sm["reference_window"],
            "reference_vs_event": sm["reference_vs_event"], "source_item_ids": [sm["scene"]], "v1_run_id": None,
            "twin_run_id": rec["run_id"], "accounting": {a["zone"]: a for a in sm["accounting"]},
            "buildings_osm": {"buildings_overlapping": int((fr > 0).sum()), "buildings_overlap_ge_25pct": int((fr >= 0.25).sum()),
                              "buildings_in_window": int((ar > 0).sum()), "overlap_m2_total": float((fr * ar).sum()),
                              "footprint_m2_total": float(ar.sum())},
            "buildings_open_buildings": {"overlapping": sm["open_buildings_overlapping"], "in_window": summary_items[0]["buildings_open_buildings"]["in_window"]},
            "roads": {"surface_m_in_signal": surf, "surface_m_in_window": summary_items[0]["roads"]["surface_m_in_window"]},
            "population": None, "sensitivity": None, "shift": None, "rain_48h_mm": _rain_48h(sm["acquired_utc"])})
    completeness = json.loads((runs["b2"] / "completeness.json").read_text())
    terrain = json.loads((runs["b2"] / "terrain_summary.json").read_text())
    summary = {"schema_version": "twin-web-1", "case_id": cfg["case_id"], "event_item": cfg["event_item"],
               "control_items": cfg["control_items"], "runs": {k: v.name for k, v in runs.items()},
               **records.code_state(ROOT), "items": summary_items, "completeness": completeness, "terrain": terrain,
               "osm_date": osm_rec["osm_database_timestamp_utc"],
               "attribution": ["Contains modified Copernicus Sentinel data (2026), processed in Google Earth Engine",
                               "JRC Global Surface Water 1.4 (EC JRC / Google)",
                               "© OpenStreetMap contributors (ODbL 1.0)", "Google Open Buildings v3 (CC BY 4.0)",
                               "WorldPop Global2 R2025A (CC BY 4.0)", dem_rec["attribution"],
                               "Basemap: Esri World Imagery (Esri, Maxar, Earthstar Geographics)",
                               "Dynamic World V1 (Brown et al. 2022, CC BY 4.0), used only to decide which footprints are drawn in 3D"]}
    sizes["summary.js"] = webexport.write_js(out / "summary.js", "TWIN_SUMMARY", summary)
    rain_csv = ROOT / cfg["rain_series"]
    if rain_csv.is_file():
        rows = _read_csv(rain_csv)
        rain = {"source": "NASA GPM IMERG V07 half-hourly, area mean over the 5 km square (satellite estimate, ~11 km cells; not a gauge)",
                "unit": "mm/h", "pass_utc": next(i["observed_at_utc"] for i in summary_items if i["item_id"] == cfg["event_item"]),
                "slots": [[r["start_utc"], round(float(r["value"]), 3)] for r in rows]}
        sizes["rain.js"] = webexport.write_js(out / "rain.js", "TWIN_RAIN", rain)
        shutil.copyfile(rain_csv, out / "downloads" / "c1_imerg_rain.csv")
        summary["attribution"].append("NASA GPM IMERG V07 (Huffman et al.)")
        sizes["summary.js"] = webexport.write_js(out / "summary.js", "TWIN_SUMMARY", summary)
    for run_key, name in (("a1", "metrics.csv"), ("b1", "exposure_summary.csv"), ("b1", "metrics.csv"),
                          ("b2", "sensitivity.csv"), ("b2", "shift_test.csv"), ("b2", "population.csv"),
                          ("b2", "buildings_two_sources.csv"), ("b2", "terrain_bins.csv"), ("b2", "DATA_GAPS.md")):
        dst = out / "downloads" / (f"{run_key}_{name}")
        shutil.copyfile(runs[run_key] / name, dst)
    for svg in (runs["b1"] / "crops").glob("*.svg"):
        shutil.copyfile(svg, out / "downloads" / f"crop_{svg.name}")
    shutil.copyfile(runs["b1"] / "demo_building.json", out / "downloads" / "b1_demo_building.json")
    n_tiles = webexport.terrarium_tiles(dem_path, out / "terrain", json.loads(
        (ROOT / "catalog" / cfg["event_item"] / f"{cfg['event_item']}.json").read_text())["bbox"])
    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"web/twin/data written: {', '.join(f'{k} {v / 1e6:.2f} MB' for k, v in sizes.items())}; "
          f"{n_tiles} terrain tiles; total {total / 1e6:.1f} MB")
    print(f"{len(bfeats)} OSM buildings + {n_ob_fill} Open Buildings gap-fill, {len(rfeats)} road segments; runs {summary['runs']}")
    if (ROOT / cfg["work_dir"] / "pointers" / "c2.json").is_file():   # hypothetical scenarios live in the same folder
        return cmd_c2_export(argparse.Namespace(config=args.config, scenarios="S1,S2,S1-n005,S1-rain50,S1-100m,S1-20m", slices="S1"))
    return 0


ALLOWED_WEB_SUFFIXES = {".html", ".js", ".json", ".csv", ".md", ".svg", ".png", ".tif", ".css", ".woff2"}


def scan_web(web: Path, secrets: list[str]) -> list[str]:
    """Public-safety checks on the static site: allowlisted file types, no secrets or absolute user paths,
    every local src/href resolves inside web/."""
    import re
    problems = []
    for p in sorted(web.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(web).as_posix()
        if p.name.startswith(".") or p.suffix.lower() not in ALLOWED_WEB_SUFFIXES:
            problems.append(f"file type not allowlisted: {rel}")
            continue
        if p.suffix in (".png", ".tif", ".woff2"):
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for s in secrets:
            if s and s in text:
                problems.append(f"secret value found in {rel}")
        for pat in (r"/Users/[A-Za-z]", r"[A-Z]:\\\\Users", r"X-Amz-" r"Signature", r"access_" r"token=", r"GEE_PROJECT=",
                    r"project-[0-9a-f]{6,}-[0-9a-f]{3,}", r"AIza[0-9A-Za-z_-]{30,}", r"-----BEGIN [A-Z ]*PRIVATE KEY"):  # some literals split so export_public does not flag this list
            if re.search(pat, text):
                problems.append(f"{pat} found in {rel}")
        if p.suffix == ".html":
            for ref in re.findall(r'(?:src|href)="([^"#?]+)"', text):
                if "://" in ref or ref.startswith(("mailto:", "data:", "javascript:")) or "${" in ref:
                    continue
                target = (p.parent / ref)
                if ref.endswith("/"):
                    target = target / "index.html"
                if not target.exists():
                    problems.append(f"broken local link in {rel}: {ref}")
    return problems


def cmd_bundle(args) -> int:
    """B4: stage a release copy of web/ (V1 viewer + twin) with checksums after public-safety checks."""
    import shutil
    cfg = load_config(args.config)
    web = ROOT / "web"
    secrets: list[str] = []   # .env is never opened; pattern checks below cover key/token shapes
    problems = scan_web(web, secrets)
    if problems:
        print("BUNDLE REFUSED:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    summary = (web / "twin/data/summary.js").read_text(encoding="utf-8")
    fp = {"web": {p.relative_to(web).as_posix(): ingest.sha256(p) for p in sorted(web.rglob("*")) if p.is_file()},
          **records.code_state(ROOT)}
    man = {"release": "R1 (interactive flood investigation)", **records.code_state(ROOT),
           "honest_description": "Interactive flood investigation: radar change study with exposure screening. "
                                 "No hydraulic model; not a validated flood map.",
           "twin_runs": json.loads(summary.split("=", 1)[1].rstrip().rstrip(";"))["runs"]}
    with records.RunWriter(ROOT / cfg["work_dir"], "R1", cfg["case_id"], "observed", fp, man) as run:
        if not run.existing:
            for p in sorted(web.rglob("*")):
                if p.is_file():
                    shutil.copyfile(p, run.path("web/" + p.relative_to(web).as_posix()))
    records.set_pointer(ROOT / cfg["work_dir"], "release", run.run_id)
    total = sum(p.stat().st_size for p in run.final.rglob("*") if p.is_file())
    print(f"Release bundle {run.run_id} -> {run.final.relative_to(ROOT)} ({total / 1e6:.1f} MB, "
          f"{len(fp['web'])} files); public-safety scan clean")
    print(f"Preview: python3 -m http.server 8080 --bind 127.0.0.1 --directory {run.final.relative_to(ROOT)}/web "
          "then open http://127.0.0.1:8080/twin/ and http://127.0.0.1:8080/")
    return 0


def cmd_review(args) -> int:
    """D2: rebuild the review queue (scenes, unusual passes, building check, model status) and record it as a run."""
    import hashlib
    from twin import refresh, review
    cfg = load_config(args.config)
    work = ROOT / cfg["work_dir"]
    try:
        _, _, _, (items, _, _, _) = build_inventory(cfg)
        history, hist_run = refresh.current_history(work, items)
        dem_rec, _ = _source(cfg, "dem")
    except (ingest.TwinInputError, refresh.RefreshError) as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    def js(name):
        t = (ROOT / "web/twin/data" / name).read_text(encoding="utf-8")
        return json.loads(t[t.index("=") + 1:].strip().rstrip(";"))
    summary = js("summary.js")
    queue = review.scene_items(history) + review.unusual_items(summary["items"], cfg["control_items"])
    c2_ptr = work / "pointers" / "c2.json"
    c2_run = None
    if c2_ptr.is_file():
        c2_run = json.loads(c2_ptr.read_text())["run_id"]
        ledgers = {f.stem: json.loads(f.read_text()) for f in sorted((work / "runs" / c2_run / "ledgers").glob("*.json"))}
        queue += review.model_status(ledgers, dem_rec["sha256"])
    flagged = [f for f in js("buildings.js")["features"] if f["properties"].get("nr") and f["properties"].get("o0", 0) > 0]
    if flagged:
        queue.append({"key": "buildings:unconfirmed-on-flood-signal", "kind": "building map check",
                      "detail": f"{len(flagged)} OSM buildings on the 30 June signal are not confirmed by 2026 radar and Sentinel-2 (T12). "
                                "Counts are kept as mapped; decide whether to report them separately."})
    fb_path = ROOT / "docs/twin/review/feedback.csv"
    try:
        feedback = review.read_feedback(fb_path)
    except ValueError as e:
        print("FEEDBACK ERROR:", e, file=sys.stderr)
        return 1
    queue = review.apply_feedback(queue, feedback)
    fb_sha = hashlib.sha256(fb_path.read_bytes()).hexdigest() if fb_path.is_file() else None
    fp = {"queue": queue, "history_run": hist_run, "c2_run": c2_run, "feedback_sha256": fb_sha}
    man = {"history_run": hist_run, "c2_run": c2_run, "feedback_sha256": fb_sha, **records.code_state(ROOT), "config_hash": records.canonical_hash(cfg)}
    with records.RunWriter(work, "D2", cfg["case_id"], "observed", fp, man) as run:
        if not run.existing:
            run.write_json("queue.json", queue)
            run.write_csv("queue.csv", queue, fields=["key", "kind", "status", "decision", "decided_by", "decided_utc", "detail", "decision_note"])
    records.set_pointer(work, "review", run.run_id)
    lines = ["# Review queue (D2)", "", f"Generated by `scripts/twin.py review`; run {run.run_id}. History {hist_run}, model run {c2_run}.",
             "Close an item by adding a row to docs/twin/review/feedback.csv (key, decision accept/reject/defer/note, note, reviewer, date_utc) and rerunning.", ""]
    for q in queue:
        lines.append(f"- **{q['status']}** `{q['key']}` ({q['kind']}): {q['detail']}" + (f" Decision: {q['decision']} by {q['decided_by']} ({q['decided_utc']})." if q["decision"] else ""))
    (ROOT / "docs/twin/REVIEW-QUEUE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    n_open = sum(q["status"] == "open" for q in queue)
    print(f"review queue {run.run_id}: {len(queue)} items, {n_open} open -> docs/twin/REVIEW-QUEUE.md")
    return 0


def cmd_refresh(args) -> int:
    """D1: compare candidate scenes (a saved STAC search summary) with the observation history. Offline."""
    from datetime import datetime, timezone

    from twin import refresh

    cfg = load_config(args.config)
    rcfg = cfg["refresh"]
    work = ROOT / cfg["work_dir"]
    cand_path = (ROOT / args.candidates) if not Path(args.candidates).is_absolute() else Path(args.candidates)
    if not cand_path.is_file():
        print(f"candidates file not found: {cand_path}", file=sys.stderr)
        return 2
    data = json.loads(cand_path.read_text(encoding="utf-8"))
    candidates = data["items"] if isinstance(data, dict) else data
    items = ingest.load_items(ROOT, cfg["collection"])
    col = json.loads((ROOT / cfg["collection"]).read_text(encoding="utf-8"))
    square = col["extent"]["spatial"]["bbox"][0]
    try:
        history, prev = refresh.current_history(work, items)
    except refresh.RefreshError as e:
        print("HISTORY ERROR:", e, file=sys.stderr)
        return 1
    plan = refresh.plan_refresh(history, candidates, rcfg["rules"], square, root=ROOT)
    now = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"History: {prev or 'V1 seed (no refresh yet)'}; watermark {plan['watermark_before']}")
    for d in plan["decisions"]:
        when = timeutil.to_wat(d["acquired_utc"]) if d.get("acquired_utc") else "?"
        print(f"  {d['decision']:12} {when:22} {d['source_id']}" + (f"  ({'; '.join(d['why'])})" if d["why"] else ""))
    print("Counts:", ", ".join(f"{k} {v}" for k, v in sorted(plan["counts"].items())))
    st = refresh.stale_status(plan["history"], now, rcfg["max_age_days"])
    print(f"Freshness at {now}: newest processed {st['newest_processed_utc']}, age {st['age_days']} days -> "
          + ("STALE" if st["stale"] else "fresh") + f" (limit {rcfg['max_age_days']} days)")
    pending = [h for h in plan["history"] if h["status"] == "discovered"]
    if pending:
        print(f"{len(pending)} scene(s) recorded but not processed into labels (needs Earth Engine; run separately).")
    if args.dry_run:
        print("Dry run: nothing written.")
        return 0
    try:
        out = refresh.apply_refresh(work, cfg["case_id"], plan, ingest.sha256(cand_path), prev,
                                    failure_log=ROOT / rcfg["failure_log"])
    except refresh.RefreshError as e:
        print("REFRESH FAILED:", e, file=sys.stderr)
        return 1
    print(("Same inputs already recorded: " if out["reused"] else "New history state: ") + out["run_id"]
          + f" (previous {out['pointer'].get('previous')})")
    return 0


def cmd_c2_inputs(args) -> int:
    """C2 step 1 (main env): DSM and permanent-water mask on a coarse model grid -> twin-work/c2/inputs.npz."""
    import numpy as np
    from twin import context
    cfg = load_config(args.config)
    try:
        _, _, grid, (items, arrays, occ, zones) = build_inventory(cfg)
        dem_rec, dem_path = _source(cfg, "dem")
    except ingest.TwinInputError as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    it = items[0]
    dem10, _, _ = context.dem_on_grid(dem_path, grid["epsg"], it.transform, it.shape)
    f = int(args.cell // 10)
    h, w = it.shape
    if h % f or w % f:
        print("cell size must divide the 5 km grid evenly", file=sys.stderr)
        return 2
    block = lambda a: a.reshape(h // f, f, w // f, f).mean(axis=(1, 3))
    dem = block(dem10)
    water = block((occ >= 50).astype(float)) >= 0.5 if occ is not None else block((arrays[cfg["event_item"]] == ingest.PERSISTENT_WATER).astype(float)) >= 0.5
    out = ROOT / cfg["work_dir"] / "c2"
    out.mkdir(parents=True, exist_ok=True)
    t = it.transform
    np.savez_compressed(out / f"inputs_{int(args.cell)}m.npz", dem=dem, water=water, cell=float(args.cell), x0=float(t[2]), y_top=float(t[5]),
                        epsg=grid["epsg"], dem_sha256=dem_rec["sha256"], vertical_datum="EGM2008", surface="DSM (includes buildings and trees)")
    print(f"{out.relative_to(ROOT)}/inputs_{int(args.cell)}m.npz: {dem.shape[0]}x{dem.shape[1]} cells of {args.cell:.0f} m; "
          f"height {np.nanmin(dem):.1f}-{np.nanmax(dem):.1f} m; permanent water {water.mean():.1%}")
    return 0


C2_DEPTH_CLASSES = [(0.10, 0.30, "10-30 cm"), (0.30, 0.60, "30-60 cm"), (0.60, None, "over 60 cm")]


def cmd_c2_export(args) -> int:
    """C2 step 3 (main env): record hypothetical scenario outputs as a verified run and export viewer data."""
    import numpy as np
    import shapely
    from affine import Affine
    from rasterio import features as rfeatures
    from shapely.geometry import shape as to_shape
    from twin import webexport
    cfg = load_config(args.config)
    work = ROOT / cfg["work_dir"]
    c2 = work / "c2"
    names = [n for n in args.scenarios.split(",") if (c2 / n / "ledger.json").is_file()]
    if not names:
        print("no scenario outputs found under twin-work/c2/", file=sys.stderr)
        return 2
    try:
        _, _, grid, (items, arrays, occ, zones) = build_inventory(cfg)
    except ingest.TwinInputError as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    epsg, t10 = grid["epsg"], items[0].transform
    ledgers = {n: json.loads((c2 / n / "ledger.json").read_text()) for n in names}
    rows, cmp_rows, web = [], [], {"label": "HYPOTHETICAL", "scenarios": {}}
    labels = arrays[cfg["event_item"]]
    observed_land = (labels != ingest.NOT_OBSERVED) & (occ == 0) if occ is not None else labels != ingest.NOT_OBSERVED
    radar = labels == ingest.LAND_LOUDER
    for n in names:
        L = ledgers[n]
        rows.append({k: L[k] for k in ("scenario", "cell_m", "rain_mm", "rain_hours", "edge_stage_m", "manning_n", "initial_storage_m3",
                                        "rain_in_m3", "boundary_net_m3", "final_storage_m3", "residual_m3", "residual_frac_of_supply",
                                        "land_share_peak_ge_0.10m", "land_cells_peak_ge_0.10m", "max_land_peak_m", "runtime_s", "engine")})
        peak = np.load(c2 / n / "peak_depth.npy")
        cell = float(L["cell_m"])
        f = int(round(cell / 10))
        peak10 = np.kron(peak, np.ones((f, f)))[: labels.shape[0], : labels.shape[1]]
        wet = peak10 >= 0.10
        both, ronly = int((radar & wet & observed_land).sum()), int((radar & ~wet & observed_land).sum())
        monly, neither = int((~radar & wet & observed_land).sum()), int((~radar & ~wet & observed_land).sum())
        cmp_rows.append({"scenario": n, "observed_land_cells": int(observed_land.sum()), "both": both, "radar_only": ronly,
                         "model_only": monly, "neither": neither,
                         "share_of_radar_cells_in_model_wet": round(both / max(both + ronly, 1), 4),
                         "share_of_model_wet_with_radar": round(both / max(both + monly, 1), 4),
                         "note": "hypothetical model vs one radar date; agreement is not validation"})
        tm = Affine(cell, 0, t10[2], 0, -cell, t10[5])
        inp = c2 / f"inputs_{int(round(cell))}m.npz"
        model_water = np.load(inp)["water"].astype(bool) if inp.is_file() else np.zeros(peak.shape, bool)

        def classes(arr):
            arr = np.where(model_water, 0.0, arr)   # the map shows water on land only, like the ledger's land shares
            feats = []
            for lo, hi, lab in C2_DEPTH_CLASSES:
                m = (arr >= lo) & ((arr < hi) if hi else True)
                if not m.any():
                    continue
                g = shapely.union_all([to_shape(gj) for gj, v in rfeatures.shapes(m.astype("uint8"), mask=m, transform=tm) if v == 1])
                feats.append({"type": "Feature", "properties": {"cls": lab, "lo": lo}, "geometry": webexport.geom_lonlat(g, epsg)})
            return {"type": "FeatureCollection", "features": feats}
        entry = {"ledger": {k: L[k] for k in ("rain_mm", "rain_hours", "edge_stage_m", "manning_n", "cell_m", "rain_in_m3", "boundary_net_m3",
                                               "final_storage_m3", "residual_frac_of_supply", "land_share_peak_ge_0.10m", "max_land_peak_m")},
                 "peak": classes(peak)}
        if n in args.slices.split(","):
            sl = np.load(c2 / n / "depth_slices.npz")
            entry["slices"] = [{"t_h": round(float(t) / 3600, 2), "fc": classes(d)} for t, d in zip(sl["t_s"], sl["depth"]) if (t / 1800) % 2 == 0]
        web["scenarios"][n] = entry
    fp = {"ledgers": ledgers, "peaks": {n: ingest.sha256(c2 / n / "peak_depth.npy") for n in names}, **records.code_state(ROOT)}
    man = {"scenario_id": names, "solver_version": ledgers[names[0]]["engine"], "grid_id": f"lekki5km-32631-model",
           "quality_flags": ["hypothetical", "surface model includes roofs", "no drains", "no infiltration", "edge water level assumed"],
           **records.code_state(ROOT), "config_hash": records.canonical_hash(cfg)}
    with records.RunWriter(work, "C2", cfg["case_id"], "hypothetical", fp, man) as run:
        if run.existing:
            print(f"Same inputs already recorded: {run.run_id}")
        else:
            run.write_csv("scenarios.csv", rows)
            run.write_csv("radar_vs_model.csv", cmp_rows)
            for n in names:
                run.write_json(f"ledgers/{n}.json", ledgers[n])
    records.set_pointer(work, "c2", run.run_id)
    out = ROOT / "web/twin/data"
    web["run_id"] = run.run_id
    size = webexport.write_js(out / "sim.js", "TWIN_SIM", web)
    for name in ("scenarios.csv", "radar_vs_model.csv"):
        (out / "downloads" / f"c2_{name}").write_bytes((run.final / name).read_bytes())
    print(f"Run {run.run_id}; web/twin/data/sim.js {size / 1e6:.2f} MB")
    for r in rows:
        print(f"  {r['scenario']:10} cell {r['cell_m']:>4.0f} m  land >=10 cm at peak {100 * r['land_share_peak_ge_0.10m']:5.1f}%  "
              f"max {r['max_land_peak_m']:.2f} m  out {-r['boundary_net_m3'] / 1e6:.2f} Mm3  budget residual {r['residual_frac_of_supply']:.1e}")
    for c in cmp_rows:
        print(f"  {c['scenario']:10} radar cells inside model-wet {100 * c['share_of_radar_cells_in_model_wet']:.1f}%; model-wet with radar {100 * c['share_of_model_wet_with_radar']:.1f}%")
    return 0


def cmd_process_scene(args) -> int:
    """D1: label one newly recorded scene with the unchanged V1 rules and mark it processed in the history.
    Needs the aligned event/reference GeoTIFFs from src/preprocess.py (Earth Engine) in outputs/aligned/."""
    import numpy as np
    import rasterio
    import shapely
    from twin import accounting, exposure, refresh, sensitivity
    cfg = load_config(args.config)
    work = ROOT / cfg["work_dir"]
    card = json.loads((ROOT / "configs/case_lekki5km.json").read_text(encoding="utf-8"))
    rules, nodata = card["labels"], card["output"]["nodata"]
    receipt = json.loads((ROOT / args.receipt).read_text(encoding="utf-8"))
    if receipt.get("dry_run"):
        print("receipt is from a dry run: no pictures were saved", file=sys.stderr)
        return 1
    case = receipt["settings_card"]["case_id"] if "case_id" in receipt.get("settings_card", {}) else args.case
    gee_ids = receipt["inputs"]["event"]["gee_image_ids"]
    if len(gee_ids) != 1:
        print(f"expected one event picture, got {len(gee_ids)}", file=sys.stderr)
        return 1
    m = refresh.S1_ID.match(gee_ids[0])
    identity = refresh._identity(m.groupdict())
    try:
        _, _, grid, (items, arrays, occ, zones) = build_inventory(cfg)
        osm_rec, feats, _ = load_osm(cfg, grid["epsg"])
        ob_rec, ob_feats = load_open_buildings(cfg, grid["epsg"])
        history, prev = refresh.current_history(work, items)
    except (ingest.TwinInputError, refresh.RefreshError) as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 1
    match = [h for h in history if h["identity"] == identity]
    if not match:
        print(f"scene {identity} is not in the observation history; run refresh first", file=sys.stderr)
        return 1
    aligned = ROOT / "outputs/aligned"
    with rasterio.open(aligned / f"{case}_event.tif") as src:
        if tuple(src.transform)[:6] != tuple(items[0].transform)[:6] or src.shape != items[0].shape or src.crs.to_epsg() != grid["epsg"]:
            print("aligned picture is not on the V1 grid", file=sys.stderr)
            return 1
        ev, profile = src.read(1), src.profile
    with rasterio.open(aligned / f"{case}_reference.tif") as src:
        rf = src.read(1)
    labels = sensitivity.relabel(ev, rf, occ, rules, nodata, rules["smooth_px"], rules["change_db"])
    acc = accounting.zone_accounting(labels, occ, zones, items[0].pixel_area_m2)
    window = exposure.window_polygon(items[0].shape, items[0].transform)
    signal = exposure.cells_to_polygon(labels == ingest.LAND_LOUDER, items[0].transform)
    counts = {}
    for name, blds in (("osm", [f for f in feats if f.kind == "building"]), ("open_buildings", ob_feats)):
        merged, _ = exposure.merge_parts(blds)
        g = np.array([shapely.make_valid(f.geom).intersection(window) for f in merged], dtype=object)
        g = g[shapely.area(g) > 0]
        counts[name] = sensitivity.overlap_counts(signal, shapely.STRtree(g), g, window)[0]
    acquired = match[0]["acquired_utc"]
    new_hist = []
    for h in history:
        h = dict(h)
        if h["identity"] == identity:
            h.update(status="processed", processed_with=gee_ids[0], processed_by="V1 rules via src/preprocess.py + twin process-scene",
                     labels_asset="labels.tif")
            if h["version"] != m["uid"]:
                h["flags"] = h["flags"] + [f"processed from Earth Engine copy (version {m['uid']}); recorded from CDSE (version {h['version']})"]
        new_hist.append(h)
    summary = {"scene": gee_ids[0], "acquired_utc": acquired, "case": case, "rules": {k: rules[k] for k in ("smooth_px", "change_db", "water_db", "persistent_pct")},
               "reference_window": receipt["inputs"]["reference"]["window"], "accounting": acc,
               "osm_buildings_overlapping": counts["osm"], "open_buildings_overlapping": counts["open_buildings"],
               "reference_vs_event": timeutil.check_reference_window(acquired, receipt["inputs"]["reference"]["window"]["start"],
                                                                      receipt["inputs"]["reference"]["window"]["end"], "retrospective")}
    fp = {"history": new_hist, "labels_sha": __import__("hashlib").sha256(labels.astype("uint8").tobytes()).hexdigest(),
          "event_sha": ingest.sha256(aligned / f"{case}_event.tif"), "reference_sha": ingest.sha256(aligned / f"{case}_reference.tif")}
    man = {"source_item_ids": [gee_ids[0]], "observed_at": acquired, "previous_history_run": prev, "grid_id": "lekki5km-32631-10m",
           "quality_flags": ["new scene processed with unchanged V1 rules", "reference after event? " + summary["reference_vs_event"]],
           **records.code_state(ROOT)}
    with records.RunWriter(work, "D1", cfg["case_id"], "observed", fp, man) as run:
        if not run.existing:
            prof = dict(profile, dtype="uint8", count=1, nodata=ingest.NOT_OBSERVED)
            with rasterio.open(run.path("labels.tif", licence="Contains modified Copernicus Sentinel data (2026)"), "w", **prof) as dst:
                dst.write(labels.astype("uint8"), 1)
            run.write_json("scene_summary.json", summary)
            run.write_json("observations.json", new_hist)
    records.set_pointer(work, "observations", run.run_id)
    t = [a for a in acc if a["zone"] == "test (east)"][0]
    w = [a for a in acc if a["zone"] == "whole"][0]
    print(f"Processed {gee_ids[0]} ({timeutil.to_wat(acquired)}) -> {run.run_id}")
    print(f"  brightening / observed land: east test {100 * t['n:land got louder'] / t['observed_land']:.2f}%, whole {100 * w['n:land got louder'] / w['observed_land']:.2f}%")
    print(f"  buildings overlapping: OSM {counts['osm']}, Open Buildings {counts['open_buildings']}")
    st = refresh.stale_status(new_hist, args.now or timeutil.to_utc_z(__import__('datetime').datetime.now(__import__('datetime').timezone.utc)),
                              cfg["refresh"]["max_age_days"])
    print(f"  freshness: newest processed {st['newest_processed_utc']}, age {st['age_days']} days -> {'STALE' if st['stale'] else 'fresh'}")
    return 0


def cmd_verify(args) -> int:
    cfg = load_config(args.config)
    run_dir = ROOT / cfg["work_dir"] / "runs" / args.run
    problems = records.verify_run(run_dir)
    print("OK" if not problems else "\n".join(problems))
    return 0 if not problems else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default="configs/twin/lekki.json")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("audit", help="check V1 files are unchanged and inputs are present")
    sub.add_parser("inventory", help="A1: read V1 Items, reconcile, write denominators")
    sub.add_parser("exposure", help="B1: buildings/roads overlapping radar brightening (needs OSM extract)")
    sub.add_parser("context", help="B2: population, terrain, 2nd building source, sensitivity, data gaps")
    sub.add_parser("web", help="B3: export viewer data to web/twin/data from the current runs")
    sub.add_parser("bundle", help="B4: public-safety scan of web/ and a checksummed release copy")
    r = sub.add_parser("refresh", help="D1: check new radar scenes against the observation history (offline)")
    r.add_argument("--candidates", required=True, help="saved STAC search summary, e.g. evidence/LIVE_2026_RADAR_SUMMARY.json")
    r.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    r.add_argument("--now", help="UTC time for the freshness check (default: now)")
    c2 = sub.add_parser("c2-inputs", help="C2: terrain and water mask on a coarse model grid (offline)")
    c2.add_argument("--cell", type=float, default=50.0)
    ce = sub.add_parser("c2-export", help="C2: record hypothetical scenario outputs and export viewer data (offline)")
    ce.add_argument("--scenarios", default="S1,S2,S1-n005,S1-rain50,S1-100m,S1-20m")
    ce.add_argument("--slices", default="S1")
    ps = sub.add_parser("process-scene", help="D1: label a recorded new scene with the V1 rules (needs outputs/aligned from preprocess)")
    ps.add_argument("--receipt", required=True, help="outputs/aligned/run-manifest_*.json from src/preprocess.py")
    ps.add_argument("--case", default=None)
    ps.add_argument("--now", default=None)
    sub.add_parser("review", help="D2: rebuild the review queue and model status; apply docs/twin/review/feedback.csv")
    v = sub.add_parser("verify", help="verify a run directory")
    v.add_argument("--run", required=True)
    args = p.parse_args(argv)
    handler = {"audit": cmd_audit, "inventory": cmd_inventory, "exposure": cmd_exposure, "context": cmd_context, "web": cmd_web, "bundle": cmd_bundle,
               "refresh": cmd_refresh, "c2-inputs": cmd_c2_inputs, "c2-export": cmd_c2_export, "process-scene": cmd_process_scene, "review": cmd_review, "verify": cmd_verify}[args.cmd]
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
