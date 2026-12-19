"""Synthetic checks for the S26 threshold search (scripts/select_thresholds.py)."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import select_thresholds as st  # noqa: E402


class ChangeThreshold(unittest.TestCase):
    def test_picks_smallest_step_where_both_controls_pass(self):
        mask = np.ones(1000, bool)
        wet = np.zeros(1000); wet[:15] = 3.2          # 1.5% above 3.0 dB, 0% above 3.5 dB
        dry = np.zeros(1000); dry[:5] = 4.2           # 0.5% above every step below 4.2 dB
        chosen, rows = st.select_change_db([wet, dry], mask, candidates=[3.0, 3.5, 4.0])
        self.assertEqual(chosen, 3.5)
        self.assertFalse(rows[0]["passes"])

    def test_only_masked_pixels_count(self):
        d = np.zeros(100); d[:50] = 10.0              # half the picture is loud, but outside the mask
        mask = np.zeros(100, bool); mask[50:] = True
        self.assertEqual(st.select_change_db([d], mask, candidates=[1.0])[0], 1.0)

    def test_fails_loudly_when_nothing_passes(self):
        d = np.full(100, 10.0)
        with self.assertRaises(ValueError):
            st.select_change_db([d], np.ones(100, bool), candidates=[1.0, 2.0])


class WaterThreshold(unittest.TestCase):
    def test_picks_highest_whole_db_with_at_most_one_percent_below(self):
        ref = np.full(1000, -8.0); ref[:7] = -18.0; ref[7:20] = -16.5   # 0.7% below -17, 2.0% below -16
        chosen, _ = st.select_water_db(ref, np.ones(1000, bool), candidates=range(-20, -14))
        self.assertEqual(chosen, -17.0)


if __name__ == "__main__":
    unittest.main()
