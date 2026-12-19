"""B1: overlap maths through the real GIS functions, checked against the kit's independent answer key
(Lekki-STAC/checks/oracle.py). All geometry here is SYNTHETIC, in a local metre grid."""
import json
import unittest

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box

from twin_tests.helpers import ROOT
from twin import exposure
from twin.exposure import Feature

# Answer key copied from checks/oracle.py (kept independent of application code).
EXPECTED = {"unique_buildings": 2, "footprint_m2": 54, "road_m": 20, "selected_m2": 200}


def oracle_signal():
    # Two adjacent selected 10 m cells covering [0,20] x [0,10]; grid origin top-left at (0, 10).
    mask = np.array([[1, 1]], dtype=bool)
    return exposure.cells_to_polygon(mask, (10.0, 0.0, 0.0, 0.0, -10.0, 10.0))


class OracleExample(unittest.TestCase):
    def test_matches_answer_key(self):
        signal = oracle_signal()
        window = box(-100, -100, 100, 100)
        self.assertAlmostEqual(signal.area, EXPECTED["selected_m2"])
        b = [Feature("A", "building", box(5, 5, 15, 15), {}), Feature("B", "building", box(20, 0, 30, 10), {}),
             Feature("C", "building", box(1, 1, 3, 3), {}), Feature("A", "building", box(5, 5, 15, 15), {})]
        rows, s = exposure.building_overlap(b, signal, window)
        self.assertEqual(s["buildings_overlapping"], EXPECTED["unique_buildings"])
        self.assertAlmostEqual(s["overlap_m2_total"], EXPECTED["footprint_m2"])
        self.assertEqual(s["duplicate_parts_merged"], 1)
        touch = [r for r in rows if r["feature_id"] == "B"][0]
        self.assertEqual(touch["overlap_m2"], 0)                      # edge touch has zero area
        road = LineString([(-5, 5), (25, 5)])
        r = exposure.road_overlap([Feature("R", "road", road, {}), Feature("R", "road", road, {})], signal, window)
        self.assertAlmostEqual(r["surface_m_in_signal"], EXPECTED["road_m"])  # duplicate counted once

    def test_threshold_sensitivity_and_partial_window(self):
        signal = oracle_signal()
        window = box(0, 0, 12, 10)                                     # cuts building A
        rows, s = exposure.building_overlap([Feature("A", "building", box(5, 5, 15, 15), {}),
                                             Feature("C", "building", box(1, 1, 3, 3), {})], signal, window)
        a = [r for r in rows if r["feature_id"] == "A"][0]
        self.assertTrue(a["partial_window"])
        self.assertAlmostEqual(a["footprint_m2_in_window"], 35)       # [5,12] x [5,10]
        self.assertEqual(s["buildings_overlap_ge_25pct"], 2)


class Geometry(unittest.TestCase):
    def test_hole_preserved(self):
        m = np.ones((3, 3), bool)
        m[1, 1] = False
        p = exposure.cells_to_polygon(m, (10.0, 0, 0, 0, -10.0, 30.0))
        self.assertAlmostEqual(p.area, 800)
        self.assertFalse(p.contains(Point(15, 15)))

    def test_bridge_reported_separately(self):
        signal = box(0, 0, 100, 100)
        r = exposure.road_overlap([Feature("1", "road", LineString([(0, 50), (100, 50)]), {"bridge": "yes"}),
                                   Feature("2", "road", LineString([(50, 0), (50, 100)]), {})], signal, signal)
        self.assertAlmostEqual(r["bridge_or_tunnel_m_in_signal"], 100)
        self.assertAlmostEqual(r["surface_m_in_signal"], 100)

    def test_facility_on_boundary_is_ambiguous(self):
        signal = box(0, 0, 10, 10)
        rows, s = exposure.facility_overlap([Feature("p1", "facility", Point(10, 5), {}),
                                             Feature("p2", "facility", Point(5, 5), {}),
                                             Feature("p2", "facility", Point(5, 5), {})], signal, box(-50, -50, 50, 50))
        self.assertEqual((s["definitive_overlapping"], s["ambiguous_boundary"], s["duplicates_merged"]), (1, 1, 1))

    def test_osm_relation_with_inner_ring(self):
        def ring(x0, y0, x1, y1):
            return [{"lon": x, "lat": y} for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))]
        el = {"type": "relation", "id": 1, "tags": {"building": "yes"}, "members": [
            {"type": "way", "role": "outer", "geometry": ring(3.540, 6.440, 3.541, 6.441)},
            {"type": "way", "role": "inner", "geometry": ring(3.5403, 6.4403, 3.5406, 6.4406)}]}
        feats, log = exposure.osm_elements_to_features([el], 32631)
        self.assertEqual(len(feats), 1)
        self.assertEqual(len(feats[0].geom.interiors if feats[0].geom.geom_type == "Polygon" else [1]), 1)

    def test_building_with_amenity_is_also_a_facility(self):
        el = {"type": "way", "id": 2, "tags": {"building": "yes", "amenity": "school"},
              "geometry": [{"lon": x, "lat": y} for x, y in
                           ((3.54, 6.44), (3.5401, 6.44), (3.5401, 6.4401), (3.54, 6.4401), (3.54, 6.44))]}
        feats, _ = exposure.osm_elements_to_features([el], 32631)
        self.assertEqual(sorted(f.kind for f in feats), ["building", "facility"])


class Coordinates(unittest.TestCase):
    def test_item_corners_round_trip_within_half_pixel(self):
        item = json.loads((ROOT / "catalog/lekki-5km-2026-06-30-flood/lekki-5km-2026-06-30-flood.json").read_text())
        w, s, e, n = item["bbox"]
        x0, y_top = 557210.0, 714930.0
        sw = exposure.to_projected({"type": "Point", "coordinates": [w, s]}, 32631)["coordinates"]
        ne = exposure.to_projected({"type": "Point", "coordinates": [e, n]}, 32631)["coordinates"]
        # The item bbox is the lon/lat envelope of the projected square, so each corner sits on the square's edge
        # in at least one axis; checking the axis order: x near 557 km (easting), y near 710-715 km (northing).
        self.assertTrue(abs(sw[0] - x0) < 5 or abs(sw[1] - (y_top - 5000)) < 5)
        self.assertTrue(abs(ne[0] - (x0 + 5000)) < 5 or abs(ne[1] - y_top) < 5)
        self.assertTrue(550000 < sw[0] < 565000 and 705000 < sw[1] < 720000)
        back = exposure.to_lonlat(Point(sw), 32631)["coordinates"]
        fwd = exposure.to_projected({"type": "Point", "coordinates": list(back)}, 32631)["coordinates"]
        self.assertLess(max(abs(fwd[0] - sw[0]), abs(fwd[1] - sw[1])), 5.0)


if __name__ == "__main__":
    unittest.main()
