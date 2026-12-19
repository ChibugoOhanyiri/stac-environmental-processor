"""C1: rainfall conversions and series validation (SYNTHETIC values; engineering checks, not field accuracy)."""
import unittest

from twin_tests.helpers import ROOT  # noqa: F401
from twin import forcing


def row(s, e, v, unit="mm/h", cell="c1"):
    return {"station_or_cell": cell, "start_utc": s, "end_utc": e, "variable": "precipitation", "value": v,
            "unit": unit, "source_id": "synthetic", "datum": "n/a", "qc": "synthetic"}


class Conversions(unittest.TestCase):
    def test_kit_oracle_10mm_per_h_for_30_min_over_1_km2(self):
        d = forcing.interval_depth_mm(10, "mm/h", 0.5)
        self.assertEqual(d, 5.0)
        self.assertEqual(forcing.gross_volume_m3(d, 1_000_000), 5000.0)

    def test_depth_unit_not_multiplied(self):
        self.assertEqual(forcing.interval_depth_mm(5, "mm", 0.5), 5)

    def test_bad_inputs(self):
        for args in ((-1, "mm/h", 1), (1, "in/h", 1), (1, "mm/h", 0)):
            with self.assertRaises(ValueError):
                forcing.interval_depth_mm(*args)
        with self.assertRaises(ValueError):
            forcing.runoff_screening_m3(100, 1.2, "x")
        with self.assertRaises(ValueError):
            forcing.runoff_screening_m3(100, 0.8, "")


class Series(unittest.TestCase):
    def test_missing_interval_is_not_dry(self):
        rows = forcing.validate_series([row("2026-06-30T00:00:00Z", "2026-06-30T00:30:00Z", 10),
                                        row("2026-06-30T01:00:00Z", "2026-06-30T01:30:00Z", 10)])
        t = forcing.window_total(rows, "2026-06-30T00:00:00Z", "2026-06-30T01:30:00Z")
        self.assertIsNone(t["depth_mm"])
        self.assertEqual(t["missing_minutes"], 30)
        self.assertEqual(forcing.window_total(rows, "2026-06-30T00:00:00Z", "2026-06-30T01:30:00Z",
                                              allow_partial=True)["covered_depth_mm"], 10.0)

    def test_complete_window_and_pro_rating(self):
        rows = forcing.validate_series([row("2026-06-30T00:00:00Z", "2026-06-30T00:30:00Z", 10),
                                        row("2026-06-30T00:30:00Z", "2026-06-30T01:00:00Z", 2)])
        self.assertEqual(forcing.window_total(rows, "2026-06-30T00:00:00Z", "2026-06-30T01:00:00Z")["depth_mm"], 6.0)
        self.assertAlmostEqual(forcing.window_total(rows, "2026-06-30T00:15:00Z", "2026-06-30T00:45:00Z")["depth_mm"], 3.0)

    def test_duplicates_overlaps_and_bad_times_rejected(self):
        a = row("2026-06-30T00:00:00Z", "2026-06-30T00:30:00Z", 1)
        for rows in ([a, dict(a)], [a, row("2026-06-30T00:15:00Z", "2026-06-30T00:45:00Z", 1)],
                     [row("2026-06-30T00:30:00Z", "2026-06-30T00:00:00Z", 1)],
                     [row("2026-06-30T00:00:00", "2026-06-30T00:30:00Z", 1)], [row("2026-06-30T00:00:00Z", "2026-06-30T00:30:00Z", "")]):
            with self.assertRaises(ValueError):
                forcing.validate_series(rows)

    def test_different_cells_may_share_times(self):
        a = row("2026-06-30T00:00:00Z", "2026-06-30T00:30:00Z", 1, cell="c1")
        b = row("2026-06-30T00:00:00Z", "2026-06-30T00:30:00Z", 1, cell="c2")
        self.assertEqual(len(forcing.validate_series([a, b])), 2)


if __name__ == "__main__":
    unittest.main()
