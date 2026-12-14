"""Cross-brand breaker replays. Only temporary ledgers and state are writable."""
import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import feedback as fb
import policy_engine as pe

NOW = dt.datetime(2026, 12, 14, 12, tzinfo=dt.timezone.utc)


def post(age, views=80, platform="threads", fmt="carousel", **metrics):
    at = (NOW - dt.timedelta(hours=age)).isoformat()
    snapshot = dict(views=views, responses=0, likes=0, shares=0, negative=0)
    if platform == "instagram":
        snapshot.update(saves=0, dms=0)
    snapshot.update(metrics)
    return (platform + "_main", platform, {"kind": "post", "format": fmt, "at": at, "slot": 0, 24: snapshot})


class BreakerReplay(unittest.TestCase):
    def test_low_delivery_interrupts_and_young_posts_are_not_failures(self):
        rows = [post(72, 112), post(46, 5, "instagram", "bh08_diagram"), post(4, 106)]
        report = fb.breaker_evidence(rows[::-1], {}, NOW)
        self.assertEqual([r["outcome"] for r in report["recent"]], ["zero", "check_distribution", "not_due"])
        self.assertEqual(report["consecutiveZeroEngagement"], 0)
        self.assertEqual(fb.breaker_evidence(rows, {}, NOW + dt.timedelta(hours=20))["consecutiveZeroEngagement"], 1)

    def test_incomplete_counters_never_prove_silence(self):
        rows = [post(76), post(60, 79), post(55), post(50, 90, "instagram", "voiced_reel"), post(40)]
        del rows[2][2][24]
        del rows[3][2][24]["saves"]
        result = fb.breaker_evidence(rows, {}, NOW)
        self.assertEqual([r["outcome"] for r in result["recent"]],
                         ["zero", "check_distribution", "pending", "pending", "zero"])
        self.assertEqual(result["consecutiveZeroEngagement"], 1)

    def test_recheck_uses_one_latest_snapshot_and_local_floor(self):
        rows = [post(72, 100), post(64, 101), post(48, 100), post(24, 99)]
        rows[1][2][48] = dict(rows[1][2][24], responses=1)
        state = {"policyConfig": {"circuitBreaker": {"earlyWarnMinViews": 100}}}
        report = fb.breaker_evidence(rows, state, NOW)
        self.assertEqual([r["outcome"] for r in report["recent"]],
                         ["zero", "engagement", "zero", "check_distribution"])
        self.assertEqual(fb.breaker_evidence(rows[:3], state, NOW)["consecutiveZeroEngagement"], 1)

    def test_apply_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "arms.json"
            history = Path(tmp) / "events.jsonl"
            p.write_text('{"circuitBreaker":{"status":"ARMED"}}')
            rows = [post(96), post(72), post(48)]
            def review(days=None, apply=False):
                return fb.review_breaker(["threads_main"], days, apply)
            cfg = {"feedback":{"postWindowDays":84}, "allowlistedProfiles":[
                dict(key="threads_main", platform="threads", id="fixture", autonomy="L2")]}
            with patch.object(fb, "config", return_value=cfg), patch.object(fb.brand, "matches_profile", return_value=True), \
                 patch.object(fb, "load_state", side_effect=lambda: pe.load_state(p)), \
                 patch.object(pe, "DEFAULT_STATE_PATH", p), patch.object(pe, "DEFAULT_HISTORY_PATH", history), \
                 patch.object(fb, "load_events", side_effect=lambda *_: ([r[2] for r in rows], {})), \
                 patch.object(fb.dt, "datetime", wraps=dt.datetime) as clock:
                clock.now.return_value = NOW
                self.assertEqual(review()["consecutiveZeroEngagement"], 3)
                self.assertFalse(history.exists())
                self.assertEqual(review(2, True)["status"], "TRIPPED")
                with self.assertRaises(fb.FeedbackError):
                    review(None, True)
                rows.append(post(-1, fmt="plain_text", responses=1))
                clock.now.return_value = NOW + dt.timedelta(hours=47, minutes=59)
                self.assertEqual(review(3, True)["status"], "TRIPPED")
                clock.now.return_value = NOW + dt.timedelta(hours=48)
                self.assertFalse(review()["canReset"])
                self.assertFalse(review(5)["canReset"])
                rows[-1][2][24]["responses"] = 0
                self.assertFalse(review(3)["canReset"])
                rows[-1][2][24]["responses"] = 1
                self.assertEqual(review(3, True)["status"], "ARMED")
                self.assertEqual(review(3, True)["consecutiveZeroEngagement"], 0)
                self.assertEqual(len(history.read_text().splitlines()), 2)
                self.assertEqual(review(5, True)["status"], "TRIPPED")
