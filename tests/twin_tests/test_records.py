"""Run records: same inputs give one state; failures leave nothing; corruption is detected; rollback works.
SYNTHETIC content only."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from twin_tests.helpers import ROOT  # noqa: F401
from twin import records


class Runs(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.work)

    def make(self, fp):
        with records.RunWriter(self.work, "T1", "case", "synthetic", fp) as run:
            if not run.existing:
                run.write_json("a.json", {"fp": fp})
        return run

    def test_same_inputs_single_state(self):
        a, b = self.make({"x": 1}), self.make({"x": 1})
        self.assertEqual(a.run_id, b.run_id)
        self.assertIsNotNone(b.existing)
        self.assertEqual(len(list((self.work / "runs").iterdir())), 1)

    def test_revised_input_new_state(self):
        self.assertNotEqual(self.make({"x": 1}).run_id, self.make({"x": 2}).run_id)

    def test_failure_leaves_no_run(self):
        with self.assertRaises(ZeroDivisionError):
            with records.RunWriter(self.work, "T1", "case", "synthetic", {"x": 3}) as run:
                run.write_json("a.json", {})
                1 / 0
        self.assertFalse((self.work / "runs").exists() and any((self.work / "runs").iterdir()))
        self.assertEqual(list((self.work / "staging").iterdir()), [])

    def test_corruption_and_undeclared_files_detected(self):
        run = self.make({"x": 4})
        (run.final / "a.json").write_text("{}")
        self.assertIn("checksum mismatch: a.json", records.verify_run(run.final))
        (run.final / "extra.txt").write_text("x")
        self.assertIn("undeclared file: extra.txt", records.verify_run(run.final))

    def test_corrupt_existing_is_rebuilt_not_trusted(self):
        run = self.make({"x": 5})
        (run.final / "a.json").write_text("{}")
        again = self.make({"x": 5})
        self.assertIsNone(again.existing)
        self.assertEqual(records.verify_run(again.final), [])

    def test_mode_validated(self):
        with self.assertRaises(ValueError):
            records.RunWriter(self.work, "T1", "case", "flood", {})

    def test_pointer_refuses_bad_run_and_rolls_back(self):
        a, b = self.make({"x": 6}), self.make({"x": 7})
        records.set_pointer(self.work, "current", a.run_id)
        records.set_pointer(self.work, "current", b.run_id)
        (b.final / "a.json").write_text("tampered")
        with self.assertRaises(RuntimeError):
            records.set_pointer(self.work, "current", b.run_id + "x")
        back = records.rollback_pointer(self.work, "current")
        self.assertEqual(back["run_id"], a.run_id)
        ptr = json.loads((self.work / "pointers/current.json").read_text())
        self.assertEqual(ptr["run_id"], a.run_id)


if __name__ == "__main__":
    unittest.main()
