"""Replay synthetic account histories through the public CLI in a disposable kit."""

from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCAN = dict(kind="scan", topic="scheduling", persona="agency", source="pain")
REPLY = dict(
    SCAN, kind="reply", target="question", freshness="fresh", style="fix", close="answer", length="short"
)
POST = dict(
    kind="post",
    topic="scheduling",
    persona="agency",
    scenario="workflow",
    hook="proof_number",
    format="text_chain",
    presentation="before_after",
)


def stamp(days, minute=0):
    day = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    return day.replace(hour=9, minute=minute, second=0, microsecond=0).isoformat()


def outcome(row, success=0, **extra):
    data = dict(at=row["at"], kind=row["kind"], hours=48, responses=success, qualified=success, negative=0)
    if row["kind"] == "post":
        data["views"] = 100
    return dict(data, **extra)


class FeedbackReplay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        shutil.copytree(ROOT / "tools", self.home / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "config.json", self.home)
        (self.home / "state").mkdir()
        shutil.copy(ROOT / "state/arms.json", self.home / "state")

    def cli(self, cmd="plan", data=None, *flags, profile="threads_main", fail=False):
        proc = subprocess.run(
            [sys.executable, "tools/feedback.py", cmd, profile, *flags],
            cwd=self.home,
            input=json.dumps(data),
            capture_output=True,
            text=True,
        )
        if fail:
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            return proc.stderr
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_outcomes_change_the_next_test_and_replay_does_not_vote_twice(self):
        options = [REPLY, dict(REPLY, style="example")]
        data = []
        for day in (6, 5, 4):
            for i, option in enumerate(options):
                row = dict(option, at=stamp(day, i))
                data += [row, outcome(row, i)]
        self.cli("record", data)
        plan = self.cli("plan", options, "--rank")
        self.assertEqual(plan["test"]["control"]["style"], "example")
        self.assertEqual(plan["test"]["vary"], "style")
        self.assertEqual(plan["test"]["challenger"]["style"], "fix")
        self.cli("record", data)
        self.assertEqual(plan, self.cli("plan", options, "--rank"))
        self.assertEqual(self.cli(profile="ig_main")["counts"]["reply"], 0)
        changed = [outcome(row, 1 - row["qualified"]) for row in data if "hours" in row]
        self.cli("record", changed, fail=True)
        self.cli("record", changed, "--correct")
        self.assertEqual(self.cli("plan", options, "--rank")["test"]["control"]["style"], "fix")

    def test_scans_include_missed_opportunities(self):
        options = [SCAN, dict(SCAN, source="comparison")]
        data = [
            dict(option, at=stamp(day, i), seen=10, eligible=i * 3)
            for day in (6, 5, 4)
            for i, option in enumerate(options)
        ]
        self.cli("record", data)
        self.assertEqual(self.cli("plan", options, "--rank")["test"]["control"]["source"], "comparison")

    def test_marginal_cold_replies_drive_volume_and_own_comments_stay_separate(self):
        data = []
        for day in (5, 4):
            for i in range(7):
                row = dict(REPLY, at=stamp(day, i))
                if i >= 5:
                    row["source"] = "own"
                data += [row, outcome(row, int(i < 2 or i >= 5))]
        self.cli("record", data)
        self.assertLess(self.cli()["cold"]["cap"], 5)
        self.cli("record", [outcome(row, 1) for row in data if "hours" in row], "--correct")
        self.assertGreater(self.cli()["cold"]["cap"], 5)

    def test_pending_is_visible_and_cannot_train(self):
        row = dict(REPLY, at=stamp(3))
        self.cli("record", [row, outcome(row, 1, hours=24)])
        plan = self.cli()
        self.assertEqual(plan["pending"][0]["at"], row["at"])
        self.assertEqual(plan["counts"]["reply"], 0)
        self.cli("record", [outcome(row, 1)])
        self.assertEqual(self.cli()["counts"]["reply"], 1)
        self.assertFalse(self.cli()["pending"])

    def test_reject_bad_rows_as_a_batch(self):
        row = dict(REPLY, at=stamp(4))
        for bad in (
            dict(row, text="private"),
            dict(row, persona="unknown"),
            dict(row, at=stamp(-1)),
            outcome(row, -1),
            dict(row, style="private"),
        ):
            self.cli("record", [row, bad], fail=True)
        self.cli("record", [row], profile="other", fail=True)
        self.assertFalse(self.cli()["pending"])

    def test_post_decisions_do_not_mix_scenarios_or_reward_views(self):
        data = []
        for day in (8, 7, 6):
            for i, scenario in enumerate(("workflow", "story")):
                for j, hook in enumerate(("pain_question", "proof_number")):
                    row = dict(POST, at=stamp(day, i * 2 + j), hook=hook, scenario=scenario)
                    data += [row, outcome(row, int(i == j), views=100 if i == j else 9000)]
        self.cli("record", data)
        for scenario, hook in (("workflow", "pain_question"), ("story", "proof_number")):
            options = [dict(POST, scenario=scenario, hook=h) for h in ("proof_number", "pain_question")]
            result = self.cli("plan", options, "--rank")
            self.assertEqual(result["test"]["control"]["hook"], hook)

    def test_tournament_uses_previous_results_and_enforces_diversity(self):
        shutil.copy(ROOT / "drafts/examples/sample-tournament.md", self.home / "variants.md")
        cmd = [
            sys.executable,
            "tools/eval_creative.py",
            "tournament",
            "variants.md",
            "--scenario",
            "workflow",
            "--feedback",
            "threads_main",
            "scheduling",
            "agency",
            "steps",
            "--format",
            "text_chain",
            "--json",
        ]

        def tournament():
            return subprocess.run(cmd, cwd=self.home, text=True, capture_output=True)

        self.assertEqual(json.loads(tournament().stdout)["survivors"][0]["hook_family"], "proof_number")
        data = []
        for day in (8, 7, 6, 5):
            row = dict(POST, at=stamp(day), hook="pain_question", presentation="steps")
            data += [row, outcome(row, 1)]
        self.cli("record", data)
        result = tournament()
        self.assertEqual(result.returncode, 0, result.stderr)
        winner = json.loads(result.stdout)["survivors"][0]
        self.assertEqual(winner["hook_family"], "pain_question")
        text = (self.home / "variants.md").read_text()
        (self.home / "variants.md").write_text(text.replace("Still asking", "Hard truth: Still asking"))
        self.assertNotEqual(tournament().returncode, 0)

    def test_early_warning_and_starvation_do_not_punish_the_hook(self):
        first = dict(POST, at=stamp(4))
        second = dict(POST, at=stamp(5))
        self.cli("record", [first, outcome(first, hours=24, likes=0), second, outcome(second, views=8)])
        report = self.cli()
        self.assertEqual(report["counts"]["post"], 0)
        self.assertEqual({w["action"] for w in report["warnings"]}, {"test_new_opener", "check_distribution"})

    def test_no_false_winner_on_one_day_and_cross_topic_is_only_a_hint(self):
        options = [REPLY, dict(REPLY, style="example")]
        data = []
        for i in range(5):
            row = dict(options[1], at=stamp(4, i))
            data += [row, outcome(row, 1)]
        self.cli("record", data)
        self.assertEqual(self.cli("plan", options, "--rank")["test"]["mode"], "probe")
        row = dict(options[1], at=stamp(5))
        self.cli("record", [row, outcome(row, 1)])
        same_test = [dict(o, topic="pricing") for o in options]
        test = self.cli("plan", same_test, "--rank")["test"]
        self.assertEqual(test["mode"], "probe")
        self.assertEqual(test["next"]["style"], "example")
        self.assertEqual(test["evidence"][1]["n"], 0)

    def test_invalid_comparisons_and_breaker(self):
        for option in (
            dict(POST, persona="small_brand", format="carousel"),
            dict(POST, scenario="story"),
            dict(POST, hook="imperative_stop"),
            dict(POST, format="voiced_reel"),
        ):
            self.cli("plan", [POST, option], "--rank", fail=True)
        path = self.home / "state/arms.json"
        state = json.loads(path.read_text())
        state["circuitBreaker"]["status"] = "TRIPPED"
        path.write_text(json.dumps(state))
        self.cli("plan", [POST, dict(POST, format="carousel")], "--rank", fail=True)
        self.cli(
            "plan",
            [dict(POST, format="plain_text", hook=h) for h in ("proof_number", "pain_question")],
            "--rank",
        )

    def test_recent_failure_reverses_old_winner(self):
        options = [POST, dict(POST, presentation="steps")]
        data = []
        for day in range(4, 13):
            for i, option in enumerate(options):
                row = dict(option, at=stamp(day, i))
                if i == 0 and day <= 6:
                    continue
                data += [row, outcome(row, i, conversions=int(i == 0))]
        self.cli("record", data)
        before = self.cli("plan", options, "--rank")["test"]
        self.assertEqual(before["control"]["presentation"], "before_after")
        for day in (6, 5, 4):
            row = dict(POST, at=stamp(day))
            self.cli("record", [row, outcome(row)])
        after = self.cli("plan", options, "--rank")["test"]
        self.assertEqual(after["control"]["presentation"], "steps")
        self.assertTrue(after["evidence"][0]["declining"])

    def test_too_early_or_wrong_time_zone_cannot_duplicate_results(self):
        row = dict(REPLY, at=stamp(1))
        self.cli("record", [row])
        self.cli("record", [outcome(row)], fail=True)
        other_zone = dt.datetime.fromisoformat(row["at"]).astimezone(dt.timezone(dt.timedelta(hours=9)))
        changed = self.cli("record", [dict(row, at=other_zone.isoformat())])
        self.assertEqual(changed["changed"], 0)

    def test_scan_quality_follows_qualified_replies_when_measured(self):
        choices = [SCAN, dict(SCAN, source="comparison")]
        batch = []
        for day in (6, 5, 4):
            for i, option in enumerate(choices):
                row = dict(REPLY, source=option["source"], at=stamp(day, i))
                batch += [
                    dict(option, seen=20, eligible=10 if i == 0 else 4, at=row["at"]),
                    row,
                    outcome(row, i),
                ]
        self.cli("record", batch)
        result = self.cli("plan", choices, "--rank")["test"]
        self.assertEqual(result["control"]["source"], "comparison")
        self.assertEqual(result["basis"], "reply_outcomes")

    def test_cold_remaining_ignores_own_and_warm_threads(self):
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        rows = [
            dict(REPLY, at=(now - dt.timedelta(seconds=i)).isoformat(), source=source)
            for i, source in enumerate(("pain", "warm", "own"))
        ]
        self.cli("record", rows)
        self.assertEqual(self.cli()["cold"]["remaining"], 4)

    def test_recent_opener_on_the_same_account_blocks_the_final_candidate(self):
        shutil.copy(ROOT / "drafts/examples/sample-threads-draft.md", self.home / "final.md")
        line = (self.home / "final.md").read_text().split("```threads-root-1\n")[1].splitlines()[0]
        cmd = [
            sys.executable,
            "tools/eval_creative.py",
            "check",
            "final.md",
            "--scenario",
            "teardown",
            "--profile",
            "threads_main",
        ]
        for key, expected in (("threads_other", 0), ("threads_main", 1)):
            (self.home / "HOOK_LAB.md").write_text(f"| 2026-01-01 | [{key}] Threads | 1 | HL | {line} |")
            proc = subprocess.run(cmd, cwd=self.home, text=True, capture_output=True)
            self.assertEqual(proc.returncode, expected, proc.stdout)

    def test_paused_profiles_expired_samples_and_active_cooldowns(self):
        old = dict(REPLY, at=stamp(35))
        self.cli("record", [old, outcome(old, 1)])
        self.assertEqual(self.cli()["counts"]["reply"], 0)
        path = self.home / "state/arms.json"
        state = json.loads(path.read_text())
        state["arms"]["personas"]["agency"]["cooldownUntil"] = "2099-01-01"
        path.write_text(json.dumps(state))
        self.cli("plan", [REPLY, dict(REPLY, style="example")], "--rank", fail=True)
        config = self.home / "config.json"
        cfg = json.loads(config.read_text())
        cfg["allowlistedProfiles"][0]["paused"] = True
        config.write_text(json.dumps(cfg))
        self.cli(fail=True)
        self.cli("record", [dict(REPLY, at=stamp(3))], fail=True)

    def test_metrics_cannot_be_recorded_without_a_delivery(self):
        row = dict(REPLY, at=stamp(4))
        self.cli("record", [outcome(row, 1)], fail=True)
        self.cli("record", [row, outcome(row, 1, negative=True)], fail=True)
        self.cli("record", [row, outcome(row, 1, responses=0)], fail=True)
        self.cli("record", [row, outcome(row, 1, message="private")], fail=True)
        self.assertFalse(self.cli()["pending"])

    def test_concurrent_retries_preserve_distinct_actions(self):
        def replay(i):
            row = dict(REPLY, at=stamp(3, i % 6))
            return self.cli("record", [row, outcome(row, 1)])["changed"]

        with ThreadPoolExecutor(max_workers=6) as pool:
            changes = list(pool.map(replay, range(18)))
        self.assertEqual(sum(changes), 12)
        self.assertEqual(self.cli()["counts"]["reply"], 6)

    def test_rejected_empty_first_import_stays_readable(self):
        self.cli("record", [], fail=True)
        self.assertEqual(self.cli()["counts"]["reply"], 0)

    def test_partial_days_do_not_reset_caps_and_negative_feedback_can_only_reduce(self):
        def day(days, count, success=0, negative=0, hours=48):
            rows = []
            for i in range(count):
                row = dict(REPLY, at=stamp(days, i))
                rows += [row, outcome(row, success, hours=hours, negative=negative)]
            return rows

        self.cli("record", day(12, 5) + day(11, 5) + day(10, 1))
        self.assertEqual(self.cli()["cold"]["cap"], 3)
        self.cli("record", day(9, 10, 1) + day(8, 10, 1) + day(7, 2, 1))
        self.assertEqual(self.cli()["cold"]["cap"], 10)
        self.cli("record", day(6, 1, negative=1))
        self.assertLess(self.cli()["cold"]["cap"], 10)
        self.cli("record", day(5, 1, negative=1, hours=24))
        self.assertEqual(self.cli()["cold"]["remaining"], 0)

    def test_overdue_outcome_blocks_growth(self):
        rows = []
        for day in (7, 6, 5):
            for i in range(5):
                row = dict(REPLY, at=stamp(day, i))
                rows.append(row)
                if day != 5 or i != 4:
                    rows.append(outcome(row, int(day > 5)))
        self.cli("record", rows)
        self.assertLessEqual(self.cli()["cold"]["cap"], 5)

    def test_exploration_keeps_moving_when_rolling_count_is_constant(self):
        choices = [POST, dict(POST, hook="pain_question")]
        batch = []
        for day in range(4, 32):
            row = dict(POST, at=stamp(day))
            batch += [row, outcome(row, 1)]
        self.cli("record", batch)
        modes = []
        for day in range(32, 42):
            row = dict(POST, at=stamp(day))
            self.cli("record", [row, outcome(row, 1)])
            modes.append(self.cli("plan", choices, "--rank")["test"]["mode"])
        self.assertEqual(modes.count("explore"), 3)

    def test_mixed_traffic_pools_within_need_and_keeps_accounts_separate(self):
        rows = []
        for i in range(12):
            row = dict(
                REPLY,
                at=stamp(i + 4),
                source=("comparison", "workflow", "pain")[i % 3],
                persona="solo_creator",
                close="question",
                style=("fix", "example")[i % 2],
            )
            rows += [row, outcome(row, i % 2)]
        self.cli("record", rows)
        result = self.cli("plan", [REPLY, dict(REPLY, style="example")], "--rank")["test"]
        self.assertEqual(result["basis"], "pooled")
        self.assertEqual(result["next"]["style"], "example")
        own = [dict(REPLY, source="own", style=s) for s in ("fix", "example")]
        self.assertEqual(self.cli("plan", own, "--rank")["test"]["mode"], "probe")

    def test_verified_timestamp_correction_moves_outcome_without_double_counting(self):
        first, second = [dict(REPLY, at=stamp(d)) for d in (4, 5)]
        self.cli("record", [first, outcome(first, 1), second])
        move = dict(kind="reply", at=first["at"], moveTo=stamp(6))
        self.cli("record", [move], fail=True)
        self.cli("record", [dict(move, moveTo=second["at"])], "--correct", fail=True)
        self.cli("record", [dict(move, moveTo=stamp(1))], "--correct", fail=True)
        self.cli("record", [move], "--correct")
        self.assertEqual(self.cli("record", [dict(outcome(first, 1), at=stamp(6))])["changed"], 0)
        self.assertEqual(self.cli()["counts"]["reply"], 1)
        self.cli("record", [outcome(first, 1)], fail=True)

    def test_low_frequency_posts_transfer_evidence_but_only_in_same_scenario(self):
        data = []
        options = [POST, dict(POST, hook="pain_question")]
        for i, choice in enumerate(options):
            for j in range(4):
                row = dict(choice, at=stamp(31 + j * 6 + i), topic="automation", format="plain_text")
                data += [row, outcome(row, i)]
        self.cli("record", data)
        result = self.cli("plan", options, "--rank")["test"]
        self.assertEqual(result["basis"], "pooled")
        self.assertEqual(result["next"]["hook"], "pain_question")
        story = self.cli("plan", [dict(o, scenario="story") for o in options], "--rank")["test"]
        self.assertEqual(story["mode"], "probe")

    def test_hollow_engagement_and_consecutive_zero_pull_trigger_strategy_switch(self):
        reel = dict(POST, format="voiced_reel", presentation="steps")
        first = dict(reel, at=stamp(8))
        second = dict(reel, at=stamp(7))
        self.cli(
            "record",
            [
                first,
                outcome(first, hours=24, views=123, likes=0, shares=0, saves=0),
                second,
                outcome(second, hours=24, views=142, likes=1, shares=0, saves=0),
            ],
            profile="ig_main",
        )
        warnings = self.cli(profile="ig_main")["warnings"]
        actions = {w["action"] for w in warnings}
        self.assertEqual(actions, {"test_new_opener", "check_topic_pull", "switch_topic_strategy"})
        pivot = next(w for w in warnings if w["action"] == "switch_topic_strategy")
        self.assertEqual(pivot["streak"], 2)

        # Missing pull counters never fabricate zeros and reset the streak.
        third = dict(reel, at=stamp(6))
        self.cli("record", [third, outcome(third, hours=24, views=150, likes=1)], profile="ig_main")
        self.assertNotIn("switch_topic_strategy", {w["action"] for w in self.cli(profile="ig_main")["warnings"]})

        # Two fresh zero-pull posts re-trigger, and a real save clears the pivot warning.
        fourth = dict(reel, at=stamp(5))
        fifth = dict(reel, at=stamp(4))
        self.cli(
            "record",
            [
                fourth,
                outcome(fourth, hours=24, views=110, likes=2, shares=0, saves=0),
                fifth,
                outcome(fifth, hours=24, views=120, likes=1, shares=0, saves=0),
            ],
            profile="ig_main",
        )
        self.assertIn("switch_topic_strategy", {w["action"] for w in self.cli(profile="ig_main")["warnings"]})

        sixth = dict(reel, at=stamp(3))
        self.cli(
            "record",
            [sixth, outcome(sixth, hours=24, views=500, likes=10, shares=2, saves=8)],
            profile="ig_main",
        )
        self.assertNotIn("switch_topic_strategy", {w["action"] for w in self.cli(profile="ig_main")["warnings"]})
