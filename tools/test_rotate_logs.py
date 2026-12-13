import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import rotate_logs as logs

TODAY = dt.date(2027, 1, 22)
TOPICS = "| Date | Topic | Angle |\n|---|---|---|\n"
HOOKS = ("## Active Hook Log\n| Date | Account | Slot | Lever | Hook Summary | Views | Likes | Verdict |\n"
         "|---|---|---|---|---|---:|---|---|\n")


class RotationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "intel").mkdir()
        self.topics = self.root / "intel/HISTORY.md"
        self.hooks = self.root / "HOOK_LAB.md"
        self.archive = self.root / "archive"

    def test_preview_boundaries_invalid_dates_and_other_tables(self):
        old = "| 2026-12-31 | a | b \\| c |\n"
        rest = ("| 2027-01-01 | d | e |\n| 2026-12-32 | bad | date |\n"
                "| 2027-01-23 | future | post |\n| 2026-11-01 | incomplete |\n"
                "\n## Other\n| 2026-08-01 | x | y |\n")
        self.topics.write_text(TOPICS + old + rest)
        self.assertEqual(logs.rotate(self.root, TODAY), {"topics": 1})
        self.assertFalse(self.archive.exists())
        self.assertIn(old, self.topics.read_text())
        logs.rotate(self.root, TODAY, True)
        self.assertEqual(self.topics.read_text(), TOPICS + rest)
        self.assertIn(old, (self.archive / "2026-12-topics.md").read_text())
        self.assertEqual(logs.rotate(self.root, TODAY, True), {"topics": 0})

    def test_hooks_require_confirmation_and_keep_sparse_profiles_and_tagged_mix(self):
        def row(n, status="HIT [48h:recorded]", account="Threads [one]", day="2026-11-30"):
            return f"| {day} | {account} | {n} | h | line {n} | 42 | 1 | {status} |\n"
        directive = "## 0. Active Strategy Directives\n" + row(100)
        tagged = "".join(row(i, "[published:case] HIT [48h:recorded]") for i in range(11))
        tail = (row(12, "HIT") + row(13, "scheduled [48h:recorded]") + row(14, "待查 [48h:recorded]") +
                row(15, account="IG [two]") + row(16, day="2027-01-08") +
                "".join(row(i) for i in range(17, 27)))
        self.hooks.write_text(directive + HOOKS + tagged + tail)
        self.assertEqual(logs.rotate(self.root, TODAY, True), {"hook-log": 1})
        self.assertEqual(self.hooks.read_text(), directive + HOOKS + tagged.split("\n", 1)[1] + tail)

    def test_archive_first_and_retry_after_concurrent_edit(self):
        line = "| 2026-12-01 | a | b |\n"
        self.topics.write_text(TOPICS + line)
        original = logs.replace
        def edit(path, old, new):
            if path == self.topics:
                self.topics.write_text(TOPICS + line + "\nnew\n")
            original(path, old, new)
        with patch.object(logs, "replace", edit), self.assertRaises(ValueError):
            logs.rotate(self.root, TODAY, True)
        logs.rotate(self.root, TODAY, True)
        self.assertEqual(self.topics.read_text(), TOPICS + "\nnew\n")
        self.assertEqual((self.archive / "2026-12-topics.md").read_text().count(line), 1)

    def test_metrics_and_explicitly_closed_experiments(self):
        metrics = self.root / "METRICS.md"
        metrics.write_text("## Recent Scorecard\n| Date | N | Note |\n|---|---:|---|\n"
                           "| **2027-01-07** | 0 | done, Active trials |\n| 2027-01-01 | 1 | pending |\n"
                           "| 2027-01-08 | 2 | keep |\n")
        tests = self.root / "HYPOTHESES.md"
        tests.write_text("| ID | Hypothesis | Goal | ICE | Status |\n|---|---|---|---|---|\n"
                         "| H1 | [spec](./experiments/a.md) | a | 1 | WON [closed:2027-01-21] |\n"
                         "| H2 | b | a | 2 | INCONCLUSIVE |\n"
                         "| H3 | c | a | 2 | ACTIVE after ITERATE [closed:2027-01-20] |\n")
        self.assertEqual(logs.rotate(self.root, TODAY, True), {"metrics": 1, "hypotheses": 1})
        self.assertNotIn("done", metrics.read_text())
        self.assertIn("H2", tests.read_text())
        self.assertIn("H3", tests.read_text())
        self.assertIn("](../experiments/a.md)", (self.archive / "2027-01-hypotheses.md").read_text())

    def test_unsafe_content_and_symlinks_leave_original(self):
        self.topics.write_text(TOPICS + "| 2026-12-31 | test | cus_" + "0" * 12 + " |\n")
        with self.assertRaises(ValueError):
            logs.rotate(self.root, TODAY, True)
        self.assertFalse(self.archive.exists())
        self.archive.symlink_to(self.root)
        with self.assertRaises(ValueError):
            logs.rotate(self.root, TODAY, True)
        self.assertIn("2026-12-31", self.topics.read_text())
