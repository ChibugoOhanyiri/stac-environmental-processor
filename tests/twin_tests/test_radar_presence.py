"""Radar presence check for building footprints (synthetic 10 m grid; values are made up)."""

import unittest

import numpy as np
from affine import Affine
from shapely.geometry import box

from twin_tests.helpers import ROOT  # noqa: F401  (puts src/ on the import path)
from twin.webexport import radar_peak


class RadarPeak(unittest.TestCase):
    def setUp(self):
        # 6 x 6 cells of 10 m; dark sand (-15 dB) with one bright cell (+2 dB) at row 1, col 1, and a gap at row 4, col 4.
        self.vv = np.full((6, 6), -15.0, dtype="float32")
        self.vv[1, 1] = 2.0
        self.vv[4, 4] = np.nan
        self.t = Affine(10, 0, 1000, 0, -10, 2000)

    def test_bright_cell_found(self):
        # A 4 m footprint inside the bright cell (x 1010-1020, y 1980-1990).
        self.assertAlmostEqual(radar_peak([box(1013, 1983, 1017, 1987)], self.vv, self.t)[0], 2.0)

    def test_footprint_on_sand_is_dark(self):
        self.assertAlmostEqual(radar_peak([box(1033, 1963, 1037, 1967)], self.vv, self.t)[0], -15.0)

    def test_touching_a_bright_neighbour_counts(self):
        # Straddles the edge between a sand cell and the bright cell: all touched cells are considered.
        self.assertAlmostEqual(radar_peak([box(1018, 1983, 1024, 1987)], self.vv, self.t)[0], 2.0)

    def test_unobserved_and_outside_give_nan(self):
        out = radar_peak([box(1043, 1953, 1047, 1957), box(5000, 5000, 5010, 5010)], self.vv, self.t)
        self.assertTrue(np.isnan(out).all())


if __name__ == "__main__":
    unittest.main()
