#!/usr/bin/env python3
"""Unit & integration tests for Agentic Content OS starter kit tools."""
from __future__ import annotations

import datetime as dt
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
import overnight_radar  # noqa: E402
import policy_engine  # noqa: E402


class TestAgenticContentOS(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = lint_copy.load_config(KIT_ROOT / "config.json")

    def test_sample_draft_passes_lint_and_eval(self) -> None:
        sample = KIT_ROOT / "drafts" / "examples" / "sample-threads-draft.md"
        self.assertTrue(lint_copy.check_file(sample, self.cfg))
        cands = eval_creative.parse_draft_markdown(sample)
        self.assertEqual(len(cands), 1)
        res = eval_creative.evaluate_candidate(cands[0], self.cfg, scenario="teardown")
        self.assertTrue(res.passed_hard_gates, res.hard_failures)
        self.assertEqual(res.hook_family, "proof_number")
        self.assertTrue(res.scenario_fit)
        self.assertGreaterEqual(res.total_score, 85.0)

    def test_tournament_ranks_scenario_matched_winners_and_disqualifies_bad_candidates(self) -> None:
        tourn = KIT_ROOT / "drafts" / "examples" / "sample-tournament.md"
        cands = eval_creative.parse_draft_markdown(tourn, platform_override="threads", account_override="official")
        self.assertEqual(len(cands), 5)
        results = [eval_creative.evaluate_candidate(c, self.cfg, scenario="teardown") for c in cands]
        # Candidates 1 (proof_number) & 2 (contrarian_truth) pass & fit teardown;
        # Candidate 3 (pain_question) passes hard gates but gets scenario mismatch penalty on teardown;
        # Candidate 4 fails polite dilution; Candidate 5 fails self-centric + URL.
        self.assertTrue(results[0].passed_hard_gates)
        self.assertTrue(results[1].passed_hard_gates)
        self.assertTrue(results[2].passed_hard_gates)
        self.assertFalse(results[3].passed_hard_gates)
        self.assertFalse(results[4].passed_hard_gates)
        self.assertTrue(results[0].scenario_fit)
        self.assertTrue(results[1].scenario_fit)
        self.assertFalse(results[2].scenario_fit)
        self.assertTrue(any("SCENARIO_HOOK_MISMATCH" in w for w in results[2].warnings))
        self.assertGreater(results[0].total_score, results[2].total_score)
        self.assertGreater(results[1].total_score, results[2].total_score)

    def test_starter_gold_calibrates_at_100_percent(self) -> None:
        rc = eval_creative.main(["calibrate", "--gold", str(KIT_ROOT / "state" / "creative_eval_gold.json")])
        self.assertEqual(rc, 0)

    def test_calibrate_detects_single_platform_bucket_drift_even_when_overall_passes(self) -> None:
        base = json.loads((KIT_ROOT / "state" / "creative_eval_gold.json").read_text(encoding="utf-8"))
        th_hit = next(i for i in base["items"] if i["platform"] == "threads" and i["verdict"] == "HIT")
        th_flop = next(i for i in base["items"] if i["platform"] == "threads" and i["verdict"] == "FLOP")
        ig_hit = next(i for i in base["items"] if i["platform"] != "threads" and i["verdict"] == "HIT")
        ig_flop = next(i for i in base["items"] if i["platform"] != "threads" and i["verdict"] == "FLOP")
        items = (
            [dict(th_hit, id=f"th_h_{n}") for n in range(5)]
            + [dict(th_flop, id=f"th_f_{n}") for n in range(4)]
            # Invert IG verdicts so IG scores 0/4 (0%) while overall is 20/24 (83.3% >= 80%).
            + [dict(ig_flop, id=f"ig_h_{n}", verdict="HIT") for n in range(2)]
            + [dict(ig_hit, id=f"ig_f_{n}", verdict="FLOP") for n in range(2)]
        )
        with tempfile.TemporaryDirectory() as tmp:
            gold_path = Path(tmp) / "gold.json"
            gold_path.write_text(json.dumps({"items": items}), encoding="utf-8")
            rc = eval_creative.main(["calibrate", "--gold", str(gold_path)])
            self.assertEqual(rc, 1)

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

    def test_replaying_one_win_cannot_prove_an_arm(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "arms.json"
            shutil.copy(policy_engine.DEFAULT_STATE_PATH, state)
            history = root / "history.jsonl"
            args = ["exp_001", "WON", "sample", 400, 1, 0, 0, False, state, root / "graveyard", history]
            for _ in range(2):
                self.assertEqual(policy_engine.cmd_grade(*args), 0)
            arm = policy_engine.load_state(state)["arms"]["channels"]["threads_carousel"]
            self.assertEqual((arm["trials"], arm["status"]), (1, "EXPLORE"))
            self.assertEqual(len(history.read_text().splitlines()), 1)
            args[1] = "KILLED"
            self.assertNotEqual(policy_engine.cmd_grade(*args), 0)
            self.assertFalse((root / "graveyard").exists())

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

            # Two independent ITERATE verdicts without activations should NOT yet mark PROVEN arm FATIGUED (requires >= 3)
            st["experiments"]["exp_002"] = st["experiments"]["exp_001"].copy()
            state_path.write_text(json.dumps(st), encoding="utf-8")
            for exp_id in ("exp_001", "exp_002"):
                policy_engine.cmd_grade(
                    exp_id=exp_id,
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
            self.assertEqual(st_after["arms"]["channels"]["threads_carousel"]["trials"], 4)
            self.assertEqual(st_after["arms"]["channels"]["threads_carousel"]["status"], "PROVEN")

    def test_lint_copy_tw_allowed_phrases_masks_false_positives(self) -> None:
        try:
            import opencc  # noqa: F401
        except ImportError:
            self.skipTest("opencc not installed")
        phrases = self.cfg["language"]["twAllowedPhrases"]
        self.assertEqual(lint_copy.find_simplified("自家私密成效", allowed_phrases=phrases), {})
        self.assertIn("脚", lint_copy.find_simplified("脚本測試", allowed_phrases=phrases))

    def test_overnight_radar_clusters_multi_outlet_breakout(self) -> None:
        cfg = overnight_radar.load_radar_config(KIT_ROOT / "config.json")
        self.assertGreaterEqual(len(cfg.get("feeds", [])), 2)
        sample_items = [
            {"title": "Meta Muse launches in Taiwan - OutletA", "source": "OutletA", "pub_ts": 100, "pub_local": "08:00 LOCAL"},
            {"title": "Hands-on with Muse personal AI agent - OutletB", "source": "OutletB", "pub_ts": 200, "pub_local": "08:10 LOCAL"},
            {"title": "Muse expands to Asia with local partners - OutletC", "source": "OutletC", "pub_ts": 300, "pub_local": "08:20 LOCAL"},
            {"title": "Unrelated quarterly update - OutletD", "source": "OutletD", "pub_ts": 150, "pub_local": "08:05 LOCAL"},
        ]
        clusters = overnight_radar.cluster_breakouts(sample_items, min_unique_outlets=3)
        self.assertTrue(clusters)
        self.assertEqual(clusters[0]["entity"], "muse")
        self.assertEqual(clusters[0]["unique_sources"], 3)

    def test_hook_family_diversity_repeated_family_and_scenario_routing(self) -> None:
        # Recent posts used 'Stop' and '拜託' (imperative_stop).
        recent = [
            "Stop building custom bots before checking API limits",
            "拜託！別再手動複製貼上排程了",
        ]
        # Different leading word ('Don't' / '先別'), SAME hook_family ('imperative_stop') -> MUST still trigger REPEATED_HOOK_FAMILY!
        diff_stem_same_family = eval_creative.CreativeCandidate(
            id="diff_stem_same_family",
            platform="threads",
            account="official",
            format="carousel",
            root="Don't pay $120/mo for 3 separate tools before checking this 1-page breakdown.",
            reply1="1. Audit your monthly stack.",
            reply2="How many tools are you paying for?",
        )
        zh_diff_stem_same_family = eval_creative.CreativeCandidate(
            id="zh_diff_stem_same_family",
            platform="threads",
            account="official",
            format="carousel",
            root="先別急著升級月付 NT$600 方案，這 3 個功能免費版就夠測。",
            reply1="1. 先列出現有排程頻率。",
            reply2="你目前每週發幾篇？",
        )
        fresh_news = eval_creative.CreativeCandidate(
            id="fresh_news",
            platform="threads",
            account="official",
            format="carousel",
            root="Platform X just dropped a 3,000-word ranking playbook overnight.",
            reply1="1. Native replies beat outbound links.",
            reply2="Which rule surprised you most?",
        )
        r_diff = eval_creative.evaluate_candidate(diff_stem_same_family, self.cfg, recent_openers=recent, scenario="launch")
        r_zh = eval_creative.evaluate_candidate(zh_diff_stem_same_family, self.cfg, recent_openers=recent, scenario="launch")
        r_news = eval_creative.evaluate_candidate(fresh_news, self.cfg, recent_openers=recent, scenario="launch")
        self.assertEqual(r_diff.hook_family, "imperative_stop")
        self.assertEqual(r_zh.hook_family, "imperative_stop")
        self.assertEqual(r_news.hook_family, "news_shock")
        self.assertTrue(any("REPEATED_HOOK_FAMILY" in w for w in r_diff.warnings))
        self.assertTrue(any("SCENARIO_HOOK_MISMATCH" in w for w in r_diff.warnings))
        self.assertTrue(any("REPEATED_HOOK_FAMILY" in w for w in r_zh.warnings))
        self.assertFalse(any("REPEATED_HOOK_FAMILY" in w for w in r_news.warnings))
        self.assertTrue(r_news.scenario_fit)
        self.assertGreater(r_news.subscores["scroll_stop_bite"], r_diff.subscores["scroll_stop_bite"])

        # In a true safety_trap scenario with no recent imperative_stop, imperative_stop MUST be accepted cleanly.
        r_safety = eval_creative.evaluate_candidate(
            diff_stem_same_family,
            self.cfg,
            recent_openers=["Platform X just dropped a new API overnight", "Hard truth: 9 out of 10 scripts fail"],
            scenario="safety_trap",
        )
        self.assertTrue(r_safety.scenario_fit)
        self.assertFalse(any("SCENARIO_HOOK_MISMATCH" in w for w in r_safety.warnings))
        self.assertFalse(any("REPEATED_HOOK_FAMILY" in w for w in r_safety.warnings))

    def test_consecutive_non_imperative_hook_family_triggers_monotony_guard(self) -> None:
        recent_contrarian = [
            "Hard truth: 9 out of 10 posts fail on line 1",
            "Why your reach tanked after adding 12 hashtags",
        ]
        third_contrarian = eval_creative.CreativeCandidate(
            id="third_contrarian",
            platform="threads",
            account="official",
            format="carousel",
            root="Unpopular opinion: 80% of growth advice kills replies in 3 days.",
            reply1="1. Track saves per reach.",
            reply2="Which metric do you check first?",
        )
        res = eval_creative.evaluate_candidate(third_contrarian, self.cfg, recent_openers=recent_contrarian)
        self.assertEqual(res.hook_family, "contrarian_truth")
        self.assertTrue(any("REPEATED_HOOK_FAMILY" in w for w in res.warnings))

    def test_lint_copy_catches_invisible_chars_and_structural_ai_tells(self) -> None:
        self.assertTrue(lint_copy.find_invisible_chars("Hello\u200bworld"))
        self.assertTrue(lint_copy.find_invisible_chars("Hard\u00a0space"))
        tells_en = lint_copy.find_structural_ai_tells("It's not just a scheduler, it's a growth engine.")
        self.assertIn("EN_NOT_JUST_ITS", tells_en)
        tells_zh = lint_copy.find_structural_ai_tells("這不只是排程工具，更是你的自動成長引擎。")
        self.assertIn("ZH_NOT_JUST_MORE", tells_zh)

    def test_ig_caption_lint_and_pre_tts_beats(self) -> None:
        bad_ig = eval_creative.CreativeCandidate(
            id="ig_over_tags",
            platform="ig_reel",
            account="official",
            format="voiced_reel",
            voiced=True,
            duration_sec=40.0,
            root="Tested 8 automation workflows.\nComment \"KIT\" for the checklist and save this post!\n#a #b #c #d #e #f",
        )
        res = eval_creative.evaluate_candidate(bad_ig, self.cfg)
        self.assertFalse(res.passed_hard_gates)
        self.assertTrue(any("IG_HASHTAG_OVER_5" in f for f in res.hard_failures))
        self.assertTrue(any("IG_COMPETING_ASKS" in w for w in res.warnings))

        script = (
            "Tested 8 free automation tools in 30 minutes.\n"
            "6 of them hid rate limits behind $49/mo paywalls.\n"
            "Comment KIT for the 8-tool scorecard."
        )
        beats = eval_creative.analyse_reel_beats(script, lang="en")
        self.assertTrue(beats["passed"], beats["issues"])
        self.assertIn("8", beats["loopTokens"])

    def test_circuit_breaker_trips_and_resets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_path = tmp_dir / "arms.json"
            history_path = tmp_dir / "policy_history.jsonl"
            shutil.copy(KIT_ROOT / "state" / "arms.json", state_path)

            # A raw count without snapshots may not stop production.
            rc = policy_engine.cmd_breaker(
                zero_engagement_streak=3,
                zero_growth_days=2,
                reset=False,
                reason=None,
                state_path=state_path,
                history_path=history_path,
            )
            self.assertNotEqual(rc, 0)
            st = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st["circuitBreaker"]["status"], "ARMED")
            self.assertFalse(policy_engine.is_breaker_active(st))

            # The independent growth guard still trips.
            rc2 = policy_engine.cmd_breaker(
                zero_engagement_streak=None,
                zero_growth_days=5,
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

            # Reset requires evidence after the full pause.
            rc3 = policy_engine.cmd_breaker(
                zero_engagement_streak=None,
                zero_growth_days=None,
                reset=True,
                reason="Lightweight probe earned 4 replies and 1 DM",
                now=dt.datetime.fromisoformat(st2["circuitBreaker"]["resumeHeavyAfter"]),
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
