"""Run the daily check only in isolated workspace fixtures."""
import datetime as dt
import json
from unittest.mock import patch
import unittest

import feedback as fb
import maintenance
import test_creative_learning as fixtures


class DailyMaintenance(unittest.TestCase):
    setUp = fixtures.CreativeReplay.setUp
    now = dt.datetime(2026, 12, 13, 3, tzinfo=dt.timezone.utc)

    def test_once_per_local_day_and_catch_up_without_new_posts(self):
        (fb.ROOT / "intel").mkdir()
        history = fb.ROOT / "intel/HISTORY.md"
        history.write_text("| Date | Topic | Angle |\n|---|---|---|\n| 2026-11-01 | a | b |\n")
        stamp = fb.ROOT / "state/maintenance.json"
        first = maintenance.daily("ig_main", self.now)
        self.assertEqual(first["markdown"]["archived"]["topics"], 1)
        self.assertEqual(first["ig_main"]["removedEntries"], 0)
        self.assertFalse((fb.ROOT / "state/feedback-ig_main.sqlite3").exists())
        before = stamp.read_bytes()
        again = maintenance.daily("ig_main", self.now + dt.timedelta(minutes=5))
        self.assertEqual(again["ig_main"]["status"], "current")
        self.assertEqual(stamp.read_bytes(), before)
        later = maintenance.daily("ig_main", self.now + dt.timedelta(days=3))
        self.assertEqual(later["markdown"]["archived"]["topics"], 0)
        self.assertEqual(later["ig_main"]["status"], "completed")
        self.assertEqual(len(json.loads(stamp.read_text())), 2)

    def test_retry_only_failed_work_and_keep_last_success(self):
        maintenance.daily("ig_main", self.now)
        later = self.now + dt.timedelta(hours=24)
        with patch.object(maintenance.opuscar, "prune", side_effect=OSError("offline")):
            result = maintenance.daily("ig_main", later)
        self.assertEqual(result["ig_main"]["status"], "retry")
        saved = json.loads((fb.ROOT / "state/maintenance.json").read_text())
        self.assertEqual(saved["ig_main"]["lastSuccess"], self.now.isoformat())
        retry = maintenance.daily("ig_main", later)
        self.assertEqual(retry["markdown"]["status"], "current")
        self.assertEqual(retry["ig_main"]["status"], "completed")

    def test_narrow_scope_does_not_mask_pending_video_run(self):
        self.assertNotIn("ig_main", maintenance.daily(now=self.now))
        with self.assertRaises(fb.FeedbackError):
            maintenance.daily("threads_main", self.now)
        self.assertEqual(maintenance.daily("ig_main", self.now)["ig_main"]["status"], "completed")
        for item in self.cfg["allowlistedProfiles"]:
            if item["key"] == "ig_main":
                item["paused"] = True
        with self.assertRaises(fb.FeedbackError):
            maintenance.daily("ig_main", self.now)

    def test_hand_off_after_new_work_rechecks_only_that_job(self):
        maintenance.daily("ig_main", self.now)
        after = maintenance.daily("ig_main", self.now, after_post=True)
        self.assertEqual(after["ig_main"]["status"], "completed")
        self.assertEqual(after["markdown"]["status"], "current")
        review = maintenance.daily("ig_main", self.now, after_review=True)
        self.assertEqual(review["ig_main"]["status"], "current")
        self.assertEqual(review["markdown"]["status"], "completed")
