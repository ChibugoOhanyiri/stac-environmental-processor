"""D2 review queue: model invalidation, unusual passes, feedback versioning (synthetic values)."""

import tempfile
import unittest
from pathlib import Path

from twin_tests.helpers import ROOT  # noqa: F401  (puts src/ on the import path)
from twin import review


def item(iid, role, n, land, rain=None):
    return {"item_id": iid, "role": role, "observed_at_wat": iid, "rain_48h_mm": rain,
            "accounting": {"test (east)": {"n:land got louder": n, "observed_land": land}}}


class Review(unittest.TestCase):
    def test_dem_change_invalidates_model(self):
        led = {"S1": {"dem_sha256": "a" * 64}, "S2": {"dem_sha256": "b" * 64}}
        out = review.model_status(led, "b" * 64)
        self.assertEqual([o["key"] for o in out], ["model:S1"])

    def test_uniform_storm_not_invalidated_by_rain_series(self):
        self.assertEqual(review.model_status({"S1": {"dem_sha256": "a"}}, "a", rain_series_used=False), [])
        self.assertEqual(len(review.model_status({"S1": {"dem_sha256": "a"}}, "a", rain_series_used=True)), 1)

    def test_unusual_pass_flagged_against_controls(self):
        items = [item("c1", "control (wet)", 8, 1000), item("n1", "newer observation", 40, 1000, 14.8),
                 item("n2", "newer observation", 10, 1000)]
        out = review.unusual_items(items, ["c1"])
        self.assertEqual([o["key"] for o in out], ["unusual:n1"])
        self.assertIn("do not call it a flood", out[0]["detail"])

    def test_processed_and_historic_scenes_not_queued(self):
        h = [{"identity": "a", "status": "processed", "acquired_utc": "t"}, {"identity": "b", "status": "discovered", "acquired_utc": "t"},
             {"identity": "c", "status": "discovered", "acquired_utc": "t", "historic_case": True}]
        self.assertEqual([o["key"] for o in review.scene_items(h)], ["scene:b"])

    def test_latest_feedback_wins_and_note_keeps_open(self):
        q = [{"key": "k1", "kind": "x", "detail": ""}, {"key": "k2", "kind": "x", "detail": ""}]
        fb = [{"key": "k1", "decision": "defer", "note": "", "reviewer": "r", "date_utc": "1"},
              {"key": "k1", "decision": "accept", "note": "", "reviewer": "r", "date_utc": "2"},
              {"key": "k2", "decision": "note", "note": "seen", "reviewer": "r", "date_utc": "1"}]
        out = {o["key"]: o for o in review.apply_feedback(q, fb)}
        self.assertEqual((out["k1"]["status"], out["k1"]["decided_utc"]), ("closed", "2"))
        self.assertEqual(out["k2"]["status"], "open")

    def test_bad_decision_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fb.csv"
            p.write_text("key,decision,note,reviewer,date_utc\nk,maybe,,r,1\n")
            with self.assertRaises(ValueError):
                review.read_feedback(p)


if __name__ == "__main__":
    unittest.main()
