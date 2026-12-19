"""A1: the V1 Item reader must accept the real catalogue and refuse damaged inputs before analysis.

Real-data tests read the committed catalogue (tracked in git). Failure tests use SYNTHETIC fixtures.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from twin_tests.helpers import ROOT, make_catalog, write_labels  # noqa: F401
from twin import accounting, ingest, timeutil


class RealCatalogue(unittest.TestCase):
    def test_all_items_reconcile_with_declared_counts(self):
        items = ingest.load_items(ROOT)
        self.assertEqual(len(items), 4)
        base = json.loads((ROOT / "docs/twin/baseline_hashes.json").read_text())["files"]
        for it in items:
            arr = ingest.read_labels(it, base[it.labels_path.relative_to(ROOT).as_posix()])
            counts = ingest.reconcile(it, arr)
            self.assertEqual(sum(counts.values()), 250000)

    def test_v1_class_codes_unchanged(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("water", ROOT / "src/water.py")
        water = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(water)
        self.assertEqual(water.LABEL_NAMES, ingest.CLASS_NAMES)


class DamagedInputs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.arr = np.array([[0, 3, 3, 1], [0, 0, 4, 1], [255, 0, 3, 1], [0, 2, 0, 0]], dtype="uint8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def load_one(self):
        return ingest.load_items(self.tmp)[0]

    def test_good_fixture_passes(self):
        make_catalog(self.tmp, self.arr)
        it = self.load_one()
        self.assertEqual(ingest.reconcile(it, ingest.read_labels(it))["land got louder"], 3)

    def test_missing_receipt_fails(self):
        make_catalog(self.tmp, self.arr, receipt=False)
        with self.assertRaisesRegex(ingest.TwinInputError, "receipt missing"):
            self.load_one()

    def test_unknown_label_code_fails(self):
        bad = self.arr.copy()
        bad[0, 0] = 7
        make_catalog(self.tmp, bad)
        it = self.load_one()
        with self.assertRaisesRegex(ingest.TwinInputError, "unknown label codes \\[7\\]"):
            ingest.read_labels(it)

    def test_bad_checksum_fails(self):
        make_catalog(self.tmp, self.arr)
        with self.assertRaisesRegex(ingest.TwinInputError, "checksum"):
            ingest.read_labels(self.load_one(), "0" * 64)

    def test_shifted_grid_fails(self):
        d = make_catalog(self.tmp, self.arr)
        write_labels(d / "labels.tif", self.arr, (10.0, 0.0, 1010.0, 0.0, -10.0, 2000.0))  # moved one pixel east
        with self.assertRaisesRegex(ingest.TwinInputError, "shifted"):
            ingest.read_labels(self.load_one())

    def test_counts_differing_from_item_fail(self):
        make_catalog(self.tmp, self.arr, counts={"no change": 1})
        it = self.load_one()
        with self.assertRaisesRegex(ingest.TwinInputError, "differ from item"):
            ingest.reconcile(it, ingest.read_labels(it))

    def test_path_traversal_and_urls_rejected(self):
        for href in ("../../../../etc/passwd", "https://example.com/labels.tif", "/tmp/labels.tif"):
            make_catalog(self.tmp, self.arr, labels_href=href)
            with self.assertRaises(ingest.TwinInputError):
                self.load_one()


class Accounting(unittest.TestCase):
    def test_classes_sum_and_unknown_distinct_from_nodata(self):
        arr = np.array([[0, 3, 4, 255]], dtype="uint8")
        occ = np.zeros(arr.shape)
        acc = accounting.zone_accounting(arr, occ, accounting.zone_masks(arr.shape, 0), 100.0)[0]
        self.assertEqual(sum(v for k, v in acc.items() if k.startswith("n:")), 4)
        self.assertEqual((acc["n:can't tell"], acc["n:not observed"], acc["observed"], acc["observed_land"]),
                         (1, 1, 3, 3))

    def test_zero_land_is_unavailable_not_zero(self):
        arr = np.array([[1, 1], [1, 1]], dtype="uint8")
        occ = np.full(arr.shape, 100.0)
        acc = accounting.zone_accounting(arr, occ, accounting.zone_masks(arr.shape, 0), 100.0)
        rows = accounting.metric_rows("r", "x", "t", acc)
        land = [r for r in rows if r["metric"] == "radar brightening / observed land" and r["zone_id"] == "whole"][0]
        self.assertEqual(land["value"], "")
        self.assertTrue(land["quality_flag"].startswith("unavailable"))

    def test_zones_match_v1_split(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("water", ROOT / "src/water.py")
        water = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(water)
        v1 = water.split_areas((500, 500), 25, "west")
        z = accounting.zone_masks((500, 500), 25, "west")
        self.assertTrue(np.array_equal(v1 == 1, z["practice (west)"]))
        self.assertTrue(np.array_equal(v1 == 2, z["test (east)"]))
        self.assertTrue(np.array_equal(v1 == 0, z["gap"]))

    def test_brightening_off_land_is_rejected(self):
        arr = np.array([[3]], dtype="uint8")
        with self.assertRaises(ValueError):
            accounting.zone_accounting(arr, np.array([[40.0]]), accounting.zone_masks((1, 1), 0), 100.0)


class Dates(unittest.TestCase):
    def test_utc_to_wat(self):
        self.assertEqual(timeutil.to_wat("2026-06-30T05:29:17Z"), "2026-06-30 06:29 WAT")

    def test_naive_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            timeutil.parse_utc("2026-06-30T05:29:17")

    def test_future_reference_rejected_prospectively(self):
        with self.assertRaisesRegex(ValueError, "future"):
            timeutil.check_reference_window("2026-06-30T05:29:17Z", "2026-08-01", "2026-09-01", "prospective")
        self.assertEqual(timeutil.check_reference_window("2026-06-30T05:29:17Z", "2026-08-01", "2026-09-01",
                                                         "retrospective"), "after-event (retrospective)")
        self.assertEqual(timeutil.check_reference_window("2026-09-22T05:29:17Z", "2026-08-01", "2026-09-01",
                                                         "prospective"), "before-event")


if __name__ == "__main__":
    unittest.main()


class LineEndings(unittest.TestCase):
    def test_crlf_and_lf_text_hash_equal_binary_untouched(self):
        d = Path(tempfile.mkdtemp())
        (d / "a.csv").write_bytes(b"x,y\r\n1,2\r\n")
        (d / "b.csv").write_bytes(b"x,y\n1,2\n")
        (d / "a.tif").write_bytes(b"\r\n")
        (d / "b.tif").write_bytes(b"\n")
        self.assertEqual(ingest.content_hash(d / "a.csv"), ingest.content_hash(d / "b.csv"))
        self.assertNotEqual(ingest.content_hash(d / "a.tif"), ingest.content_hash(d / "b.tif"))
        shutil.rmtree(d)
