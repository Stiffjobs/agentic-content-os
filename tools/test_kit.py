#!/usr/bin/env python3
"""Unit & integration tests for Agentic Content OS starter kit tools."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent

import sys
sys.path.insert(0, str(KIT_ROOT / "tools"))

import eval_creative  # noqa: E402
import lint_copy  # noqa: E402
import policy_engine  # noqa: E402


class TestAgenticContentOS(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = lint_copy.load_config(KIT_ROOT / "config.json")

    def test_sample_draft_passes_lint_and_eval(self) -> None:
        sample = KIT_ROOT / "drafts" / "examples" / "sample-threads-draft.md"
        self.assertTrue(lint_copy.check_file(sample, self.cfg))
        cands = eval_creative.parse_draft_markdown(sample)
        self.assertEqual(len(cands), 1)
        res = eval_creative.evaluate_candidate(cands[0], self.cfg)
        self.assertTrue(res.passed_hard_gates, res.hard_failures)
        self.assertGreaterEqual(res.total_score, 80.0)

    def test_tournament_ranks_winner_and_disqualifies_bad_candidate(self) -> None:
        tourn = KIT_ROOT / "drafts" / "examples" / "sample-tournament.md"
        cands = eval_creative.parse_draft_markdown(tourn, platform_override="threads", account_override="official")
        self.assertEqual(len(cands), 3)
        results = [eval_creative.evaluate_candidate(c, self.cfg) for c in cands]
        # Candidate 1 passes with high score; Candidate 2 fails polite dilution; Candidate 3 fails self-centric + URL
        self.assertTrue(results[0].passed_hard_gates)
        self.assertFalse(results[1].passed_hard_gates)
        self.assertFalse(results[2].passed_hard_gates)
        self.assertGreater(results[0].total_score, results[1].total_score)
        self.assertGreater(results[0].total_score, results[2].total_score)

    def test_starter_gold_calibrates_at_100_percent(self) -> None:
        rc = eval_creative.main(["calibrate", "--gold", str(KIT_ROOT / "state" / "creative_eval_gold.json")])
        self.assertEqual(rc, 0)

    def test_policy_engine_small_n_guard_and_graveyard_cooldown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_path = tmp_dir / "arms.json"
            graveyard_path = tmp_dir / "GRAVEYARD.md"
            history_path = tmp_dir / "policy_history.jsonl"

            shutil.copy(KIT_ROOT / "state" / "arms.json", state_path)
            shutil.copy(KIT_ROOT / "GRAVEYARD.md", graveyard_path)

            # Starved kill attempt (impressions=50 < 300) should downgrade to INCONCLUSIVE
            rc = policy_engine.cmd_grade(
                exp_id="exp_001",
                verdict="KILLED",
                learning="Too few impressions to judge",
                impressions=50,
                clicks=0,
                activations=0,
                conversions=0,
                force=False,
                state_path=state_path,
                graveyard_path=graveyard_path,
                history_path=history_path,
            )
            self.assertEqual(rc, 0)
            st = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st["experiments"]["exp_001"]["verdict"], "INCONCLUSIVE")

            # Sufficient impressions kill (impressions=400 >= 300) should graveyard & append GRAVEYARD.md
            rc2 = policy_engine.cmd_grade(
                exp_id="exp_001",
                verdict="KILLED",
                learning="Confirmed zero engagement after 400 impressions",
                impressions=400,
                clicks=0,
                activations=0,
                conversions=0,
                force=False,
                state_path=state_path,
                graveyard_path=graveyard_path,
                history_path=history_path,
            )
            self.assertEqual(rc2, 0)
            st2 = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st2["experiments"]["exp_001"]["verdict"], "KILLED")
            self.assertEqual(st2["arms"]["channels"]["threads_carousel"]["status"], "GRAVEYARD")
            self.assertIn("exp_001", graveyard_path.read_text(encoding="utf-8"))

    def test_zero_pii_guard_rejects_emails(self) -> None:
        with self.assertRaises(ValueError):
            policy_engine.check_zero_pii("Contact alice@example.com for details", "test")
        self.assertTrue(eval_creative.check_zero_pii("customer cus_AbCdEfGh1234", "test"))

    def test_policy_engine_does_not_prematurely_fatigue_proven_arm_on_iterate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_path = tmp_dir / "arms.json"
            graveyard_path = tmp_dir / "GRAVEYARD.md"
            history_path = tmp_dir / "policy_history.jsonl"

            shutil.copy(KIT_ROOT / "state" / "arms.json", state_path)
            shutil.copy(KIT_ROOT / "GRAVEYARD.md", graveyard_path)

            st = json.loads(state_path.read_text(encoding="utf-8"))
            st["arms"]["channels"]["threads_carousel"].update({"status": "PROVEN", "wins": 2, "trials": 2, "consecutiveDeclines": 0})
            state_path.write_text(json.dumps(st), encoding="utf-8")

            # Two ITERATE verdicts without activations should NOT yet mark PROVEN arm FATIGUED (requires >= 3)
            for _ in range(2):
                policy_engine.cmd_grade(
                    exp_id="exp_001",
                    verdict="ITERATE",
                    learning="Partial leading signal, refining CTA",
                    impressions=450,
                    clicks=5,
                    activations=0,
                    conversions=0,
                    force=False,
                    state_path=state_path,
                    graveyard_path=graveyard_path,
                    history_path=history_path,
                )
            st_after = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st_after["arms"]["channels"]["threads_carousel"]["status"], "PROVEN")

    def test_lint_copy_tw_allowed_phrases_masks_false_positives(self) -> None:
        try:
            import opencc  # noqa: F401
        except ImportError:
            self.skipTest("opencc not installed")
        phrases = self.cfg["language"]["twAllowedPhrases"]
        self.assertEqual(lint_copy.find_simplified("自家私密成效", allowed_phrases=phrases), {})
        self.assertIn("脚", lint_copy.find_simplified("脚本測試", allowed_phrases=phrases))

    def test_circuit_breaker_trips_and_resets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_path = tmp_dir / "arms.json"
            history_path = tmp_dir / "policy_history.jsonl"
            shutil.copy(KIT_ROOT / "state" / "arms.json", state_path)

            # 2 zero-engagement posts should stay ARMED (limit=3)
            rc = policy_engine.cmd_breaker(
                zero_engagement_streak=2,
                zero_growth_days=2,
                reset=False,
                reason=None,
                state_path=state_path,
                history_path=history_path,
            )
            self.assertEqual(rc, 0)
            st = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st["circuitBreaker"]["status"], "ARMED")
            self.assertFalse(policy_engine.is_breaker_active(st))

            # 3 consecutive zero-engagement posts MUST TRIP the breaker
            rc2 = policy_engine.cmd_breaker(
                zero_engagement_streak=3,
                zero_growth_days=2,
                reset=False,
                reason=None,
                state_path=state_path,
                history_path=history_path,
            )
            self.assertEqual(rc2, 0)
            st2 = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st2["circuitBreaker"]["status"], "TRIPPED")
            self.assertTrue(policy_engine.is_breaker_active(st2))
            self.assertIsNotNone(st2["circuitBreaker"]["resumeHeavyAfter"])

            # Reset restores ARMED
            rc3 = policy_engine.cmd_breaker(
                zero_engagement_streak=None,
                zero_growth_days=None,
                reset=True,
                reason="Lightweight probe earned 4 replies and 1 DM",
                state_path=state_path,
                history_path=history_path,
            )
            self.assertEqual(rc3, 0)
            st3 = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st3["circuitBreaker"]["status"], "ARMED")
            self.assertFalse(policy_engine.is_breaker_active(st3))

    def test_zero_engagement_early_kill_bypasses_small_n_above_early_warn_floor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_path = tmp_dir / "arms.json"
            graveyard_path = tmp_dir / "GRAVEYARD.md"
            history_path = tmp_dir / "policy_history.jsonl"
            shutil.copy(KIT_ROOT / "state" / "arms.json", state_path)
            shutil.copy(KIT_ROOT / "GRAVEYARD.md", graveyard_path)

            # 40 views (< earlyWarnMinViews=80) STILL protected even with --zero-engagement
            policy_engine.cmd_grade(
                exp_id="exp_001",
                verdict="KILLED",
                learning="Tiny 40v sample",
                impressions=40,
                clicks=0,
                activations=0,
                conversions=0,
                force=False,
                zero_engagement=True,
                state_path=state_path,
                graveyard_path=graveyard_path,
                history_path=history_path,
            )
            st_tiny = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st_tiny["experiments"]["exp_001"]["verdict"], "INCONCLUSIVE")

            # 100 views (>= earlyWarnMinViews=80, < starvedMinImpressions=300) with zero engagement MUST allow KILLED
            policy_engine.cmd_grade(
                exp_id="exp_001",
                verdict="KILLED",
                learning="100 views with zero likes/comments/shares/DM (off-ICP topic)",
                impressions=100,
                clicks=0,
                activations=0,
                conversions=0,
                force=False,
                zero_engagement=True,
                state_path=state_path,
                graveyard_path=graveyard_path,
                history_path=history_path,
            )
            st_killed = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st_killed["experiments"]["exp_001"]["verdict"], "KILLED")
            self.assertEqual(st_killed["arms"]["channels"]["threads_carousel"]["status"], "GRAVEYARD")


if __name__ == "__main__":
    unittest.main()
