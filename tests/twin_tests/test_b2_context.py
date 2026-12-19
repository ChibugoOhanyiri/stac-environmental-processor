"""B2: population redistribution, binned shares and the fast overlap path. SYNTHETIC fixtures only."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio.transform import from_origin
from shapely.geometry import box

from twin_tests.helpers import ROOT  # noqa: F401
from twin import context, exposure, sensitivity
from twin.exposure import Feature


class Population(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "pop.tif"
        # 0.001 deg cells near Lekki; counts 10, 20, 30 ... ; one cell without an estimate.
        arr = (np.arange(1, 101, dtype="float32").reshape(10, 10)) * 10
        arr[0, 0] = -99999
        with rasterio.open(self.path, "w", driver="GTiff", height=10, width=10, count=1, dtype="float32",
                           crs="EPSG:4326", transform=from_origin(3.540, 6.450, 0.001, 0.001), nodata=-99999) as f:
            f.write(arr, 1)
        self.cell = lambda r, c: shapely.geometry.shape(exposure.to_projected(
            {"type": "Polygon", "coordinates": [[[3.540 + c * .001, 6.450 - r * .001], [3.541 + c * .001, 6.450 - r * .001],
                                                 [3.541 + c * .001, 6.449 - r * .001], [3.540 + c * .001, 6.449 - r * .001],
                                                 [3.540 + c * .001, 6.450 - r * .001]]]}, 32631))

    def test_whole_cell_gives_its_count_and_half_cell_half(self):
        c = self.cell(5, 5)                      # value (5*10+5+1)*10 = 560
        b = c.bounds
        half = box(b[0], b[1], (b[0] + b[2]) / 2, b[3]).intersection(c)
        win = box(*self.cell(2, 2).union(self.cell(8, 8)).envelope.bounds)
        out = context.population_overlap(self.path, {"full": c, "half": half}, win, 32631)
        self.assertAlmostEqual(out["full"], 560, delta=0.5)
        self.assertAlmostEqual(out["half"], 280, delta=1.0)

    def test_missing_estimate_is_counted_not_zeroed(self):
        win = self.cell(0, 0).union(self.cell(0, 1)).envelope
        out = context.population_overlap(self.path, {}, win, 32631)
        self.assertGreaterEqual(out["cells_no_estimate_in_window"], 1)


class Bins(unittest.TestCase):
    def test_share_and_unavailable_bins(self):
        v = np.array([0.5, 1.5, 1.5, 3.0])
        sel = np.array([True, True, False, False])
        rows = context.binned_share(v, sel, np.ones(4, bool), [0, 1, 2, 10, 20], min_cells=2)
        self.assertEqual([r["share"] for r in rows], [1.0, 0.5, 0.0, None])
        self.assertEqual([r["quality_flag"] for r in rows], ["low coverage", "ok", "low coverage", "unavailable"])


class FastOverlap(unittest.TestCase):
    def test_matches_reference_implementation(self):
        rng = np.random.default_rng(0)
        mask = rng.random((40, 40)) > 0.7
        signal = exposure.cells_to_polygon(mask, (10.0, 0, 0, 0, -10.0, 400.0))
        window = box(0, 0, 400, 400)
        blds = [Feature(str(i), "building", box(x, y, x + 13, y + 9), {})
                for i, (x, y) in enumerate(rng.uniform(0, 380, (200, 2)))]
        _, ref = exposure.building_overlap(blds, signal, window)
        geoms = np.array([b.geom for b in blds], dtype=object)
        n, a = sensitivity.overlap_counts(signal, shapely.STRtree(geoms), geoms, window)
        self.assertEqual(n, ref["buildings_overlapping"])
        self.assertAlmostEqual(a, ref["overlap_m2_total"], places=6)

    def test_shift_moves_signal_ten_metres(self):
        s = sensitivity.shifted(box(0, 0, 10, 10), "north")
        self.assertEqual(s.bounds, (0, 10, 10, 20))


if __name__ == "__main__":
    unittest.main()
