"""D1 refresh and observation history. SYNTHETIC scene records and temporary work folders only."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from twin import ingest, records, refresh  # noqa: E402

SQUARE = [3.5174, 6.4224, 3.5626, 6.4677]
RULES = {"platforms": ["sentinel-1d"], "orbit_direction": "descending", "relative_orbit": 95, "polarizations": ["VV", "VH"]}
BBOX = [2.8, 5.2, 5.3, 7.0]


def sid(day, uid="AAAA", mission="S1D", cog=True):
    return f"{mission}_IW_GRDH_1SDV_2026{day}T052918_2026{day}T052947_003636_0067B4_{uid}" + ("_COG" if cog else "")


def cand(day, uid="AAAA", **kw):
    rec = {"id": sid(day, uid, kw.pop("mission", "S1D")), "datetime_utc": f"2026-{day[:2]}-{day[2:]}T05:29:18.1Z",
           "orbit_direction": "descending", "relative_orbit": 95, "polarizations": ["VV", "VH"], "bbox": BBOX}
    rec.update(kw)
    return rec


ITEMS = [SimpleNamespace(item_id="flood", datetime_utc="2026-06-30T05:29:17Z",
                         input_image_ids={"event": [sid("0630", "3AD2", cog=False)]}),
         SimpleNamespace(item_id="dry", datetime_utc="2026-09-22T05:29:21Z",
                         input_image_ids={"event": [sid("0922", "BBBB", cog=False)]})]


class Plan(unittest.TestCase):
    def setUp(self):
        self.hist = refresh.seed_history(ITEMS)

    def decide(self, cands, root=None):
        return refresh.plan_refresh(self.hist, cands, RULES, SQUARE, root=root)

    def test_new_scene_after_watermark(self):
        p = self.decide([cand("1004")])
        self.assertEqual(p["counts"], {"new": 1})
        self.assertEqual(p["watermark_after"], "2026-10-04T05:29:18Z")

    def test_duplicate_in_history_and_within_batch(self):
        p = self.decide([cand("1004"), cand("1004")])
        self.assertEqual(p["counts"], {"new": 1, "duplicate": 1})
        again = refresh.plan_refresh(p["history"], [cand("1004")], RULES, SQUARE)
        self.assertEqual(again["counts"], {"duplicate": 1})
        self.assertFalse(again["changed"])

    def test_cog_copy_with_same_version_is_duplicate(self):
        p = self.decide([cand("0630", "3AD2")])
        self.assertEqual(p["counts"], {"duplicate": 1})

    def test_revised_historic_scene_is_flagged_not_swapped(self):
        p = self.decide([cand("0630", "9070")])
        self.assertEqual(p["counts"], {"revised": 1})
        flood = [h for h in p["history"] if h["item_id"] == "flood"]
        self.assertEqual(flood[0]["version"], "3AD2")  # case scene unchanged
        new = [h for h in p["history"] if h["version"] == "9070"][0]
        self.assertEqual(new["status"], "discovered")
        self.assertTrue(any("historic case" in f for f in new["flags"]))

    def test_late_scene_is_kept_and_flagged(self):
        p = self.decide([cand("0718")])
        self.assertEqual(p["counts"], {"late": 1})
        self.assertEqual(p["watermark_after"], p["watermark_before"])

    def test_incompatible_scenes(self):
        p = self.decide([cand("1004", mission="S1A"), cand("1005", orbit_direction="ascending"),
                         cand("1006", relative_orbit=168), cand("1007", polarizations=["VV"]),
                         cand("1008", bbox=[3.53, 6.0, 4.0, 7.0])])
        self.assertEqual(p["counts"], {"incompatible": 5})
        self.assertFalse(p["changed"])

    def test_malformed_records_rejected(self):
        p = self.decide([{"id": "not-a-product"}, {**cand("1004"), "datetime_utc": None}])
        self.assertEqual(p["counts"], {"rejected": 2})

    def test_bad_checksum_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "scene.tif"
            f.write_bytes(b"synthetic")
            good = ingest.sha256(f)
            p = self.decide([cand("1004", local_path="scene.tif", sha256="0" * 64),
                             cand("1005", local_path="scene.tif", sha256=good),
                             cand("1006", local_path="missing.tif", sha256=good)], root=Path(d))
        self.assertEqual([x["decision"] for x in p["decisions"]], ["rejected", "new", "rejected"])
        self.assertIn("checksum mismatch", p["decisions"][0]["why"])

    def test_stale_is_by_age_not_by_failure(self):
        fresh = refresh.stale_status(self.hist, "2026-10-10T00:00:00Z", 25)
        old = refresh.stale_status(self.hist, "2026-11-01T00:00:00Z", 25)
        self.assertFalse(fresh["stale"])
        self.assertTrue(old["stale"])
        # A discovered-but-unprocessed scene does not make the state fresh.
        p = self.decide([cand("1030")])
        self.assertTrue(refresh.stale_status(p["history"], "2026-11-01T00:00:00Z", 25)["stale"])


class Apply(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name)
        self.log = self.work / "logs" / "fail.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def run_refresh(self, cands, build=None):
        hist, prev = refresh.current_history(self.work, ITEMS)
        plan = refresh.plan_refresh(hist, cands, RULES, SQUARE)
        return refresh.apply_refresh(self.work, "synthetic", plan, "c" * 64, prev, build=build, failure_log=self.log)

    def pointer(self):
        return json.loads((self.work / "pointers" / "observations.json").read_text())

    def test_same_input_twice_gives_one_state(self):
        a = self.run_refresh([cand("1004")])
        b = self.run_refresh([cand("1004")])
        self.assertFalse(a["reused"])
        self.assertEqual(a["run_id"], b["run_id"])
        self.assertTrue(b["reused"])
        self.assertEqual(len(list((self.work / "runs").iterdir())), 1)

    def test_new_input_gives_new_state_and_rollback(self):
        a = self.run_refresh([cand("1004")])
        b = self.run_refresh([cand("1016")])
        self.assertNotEqual(a["run_id"], b["run_id"])
        self.assertEqual(self.pointer()["previous"], a["run_id"])
        hist, _ = refresh.current_history(self.work, ITEMS)
        self.assertEqual(len(hist), 4)
        records.rollback_pointer(self.work, "observations")
        self.assertEqual(self.pointer()["run_id"], a["run_id"])

    def test_failed_update_keeps_last_good_state(self):
        good = self.run_refresh([cand("1004")])

        def broken(entries, run):
            run.write_json("partial.json", {"half": True})
            raise OSError("synthetic processing failure")

        with self.assertRaises(refresh.RefreshError):
            self.run_refresh([cand("1016")], build=broken)
        self.assertEqual(self.pointer()["run_id"], good["run_id"])
        self.assertEqual(records.verify_run(self.work / "runs" / good["run_id"]), [])
        self.assertEqual(len(list((self.work / "runs").iterdir())), 1)
        self.assertFalse(any((self.work / "staging").iterdir()))
        logged = [json.loads(x) for x in self.log.read_text().splitlines()]
        self.assertEqual(logged[-1]["kept_state"], good["run_id"])
        # Retrying without the failure succeeds: the failed scene was not marked as ingested.
        ok = self.run_refresh([cand("1016")])
        self.assertNotEqual(ok["run_id"], good["run_id"])

    def test_corrupted_current_history_is_refused(self):
        a = self.run_refresh([cand("1004")])
        f = self.work / "runs" / a["run_id"] / "observations.json"
        f.write_text("[]")
        with self.assertRaises(refresh.RefreshError):
            refresh.current_history(self.work, ITEMS)


if __name__ == "__main__":
    unittest.main()
