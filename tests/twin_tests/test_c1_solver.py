"""C1 synthetic solver checks. Skipped unless ANUGA is installed (.venv-model).

Run: .venv-model/bin/python -m unittest tests.twin_tests.test_c1_solver
SYNTHETIC basins only; these do not describe Lekki.
"""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HAS_ANUGA = importlib.util.find_spec("anuga") is not None


@unittest.skipUnless(HAS_ANUGA, "ANUGA not installed (model environment only)")
class SolverChecks(unittest.TestCase):
    def test_all_synthetic_checks_pass(self):
        spec = importlib.util.spec_from_file_location("c1_solver_checks", ROOT / "scripts" / "c1_solver_checks.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["c1_solver_checks"] = mod
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "c1.json"
            code = mod.main(["--out", str(out), "--n", "8"])
            report = json.loads(out.read_text())
        failed = [c["check"] for c in report["checks"] if not c["pass"]]
        self.assertEqual(failed, [])
        self.assertEqual(code, 0)
        # Hand calculation, independent of the solver: 36 mm/h for 0.5 h = 18 mm over 200 m x 200 m = 720 m3.
        self.assertAlmostEqual(report["cases"]["flat_closed"]["rain_in_m3"], 720.0, places=6)
        self.assertAlmostEqual(report["cases"]["flat_closed"]["stored_m3"], 720.0, places=2)


@unittest.skipUnless(HAS_ANUGA, "ANUGA not installed (model environment only)")
class HypotheticalScenario(unittest.TestCase):
    """C2 script on a SYNTHETIC 6x6 sloped grid with a water strip on the low side."""

    def test_budget_closes_and_outputs_written(self):
        import numpy as np

        spec = importlib.util.spec_from_file_location("c2_hypothetical", ROOT / "scripts" / "c2_hypothetical.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as d:
            dem = np.tile(np.linspace(3.0, 0.0, 6), (6, 1))
            water = np.zeros((6, 6), bool)
            water[:, -1] = True
            np.savez(Path(d) / "in.npz", dem=dem, water=water, cell=50.0, x0=0.0, y_top=300.0, epsg=32631,
                     dem_sha256="synthetic", vertical_datum="synthetic", surface="synthetic")
            code = mod.main(["--inputs", str(Path(d) / "in.npz"), "--out", str(Path(d) / "o"), "--rain-mm", "20",
                             "--hours", "1", "--after-hours", "0.5", "--edge-stage", "0.2"])
            ledger = json.loads((Path(d) / "o" / "ledger.json").read_text())
            peak = np.load(Path(d) / "o" / "peak_depth.npy")
        self.assertEqual(code, 0)
        self.assertAlmostEqual(ledger["rain_in_m3"], 0.020 * 300 * 300, places=3)  # 20 mm over 9 ha, by hand
        self.assertLess(ledger["residual_frac_of_supply"], 0.01)
        self.assertGreater(ledger["initial_storage_m3"], 0)  # water strip pre-filled to the edge level
        self.assertEqual(peak.shape, (6, 6))
        self.assertTrue((peak >= 0).all())


if __name__ == "__main__":
    unittest.main()
