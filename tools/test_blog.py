"""Blog checks run only against a disposable site and mocked public pages."""
from datetime import date, timedelta
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import blog


class BlogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.site = root / "site"
        self.content = self.site / "articles"
        self.draft = root / "drafts/blog/guide"
        for folder in (root / "tools", self.content / "other", self.draft):
            folder.mkdir(parents=True)
        self.lint = root / "tools/lint_copy.py"
        self.lint.write_text("")
        self.cfg = dict(autonomy="L1", siteRoot=str(self.site), contentDir="articles",
                        routes={"en": "/en/blog", "zh": "/blog"}, minRelated=1, cta="/start",
                        origin="https://example.test", backlog="ideas.md",
                        notFoundHeadings={"en": "Missing", "zh": "查無文章"})
        (root / "config.json").write_text(json.dumps(dict(blog=self.cfg, timezone="UTC",
                                                        northStar=dict(metric="paid"))))
        (self.site / "ideas.md").write_text("- [ ] `guide`\n- [ ] `other`\n- [ ] **3. `next`**\n- [x] `old`")
        self.blog = blog.Blog(root)
        self.blog.today = date(2026, 1, 1)
        for lang in self.cfg["routes"]:
            (self.content / f"other/{lang}.md").write_text("title: Other")
            (self.draft / f"{lang}.md").write_text(
                f"---\ntitle: '{lang}'\nexcerpt: Intro\npublishedAt: '2026-01-01'\nwordCount: 24\n"
                "---\n## Steps\n[Related](/blog/other) [Try](/start)\n")
        self.public = False
        mock = patch.object(blog, "fetch", side_effect=self.fetch)
        mock.start()
        self.addCleanup(mock.stop)

    def fetch(self, url):
        page = blog.Page()
        lang = "en" if "/en/" in url else "zh"
        if url.endswith("/guide") and not self.public:
            page.feed(f"<h1>{self.cfg['notFoundHeadings'][lang]}</h1>")
        else:
            title = "Other" if url.endswith("/other") else lang
            page.feed(f'<link href="{url}" rel="canonical"><h1>{title}</h1>')
        return page

    def test_plan_and_dry_run(self):
        self.assertEqual(self.blog.plan()["backlog"], ["next"])
        self.assertEqual(self.blog.plan()["drafts"], ["guide"])
        self.blog.check("guide", online=True)
        self.assertFalse((self.content / "guide").exists())
        self.assertFalse(self.blog.state.exists())

    def test_gate_and_conflicts(self):
        digest = self.blog.check("guide")[1]
        path = self.draft / "en.md"
        path.write_text(path.read_text() + "Edited")
        with self.assertRaisesRegex(ValueError, "Approval"):
            self.blog.stage("guide", digest)
        self.public = True
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.blog.check("guide", online=True)
        self.assertFalse((self.content / "guide").exists())
        self.lint.write_text("raise SystemExit(1)")
        with self.assertRaises(subprocess.CalledProcessError):
            self.blog.check("guide")

    def test_handoff_confirm_and_windows(self):
        digest = self.blog.check("guide")[1]
        self.blog.stage("guide", digest)
        self.assertEqual(self.blog.plan()["verifyHandoff"], ["guide"])
        with self.assertRaises(ValueError):
            self.blog.stage("guide", digest)
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.blog.confirm("guide", "2026-01-01")
        self.public = True
        self.blog.confirm("guide", "2026-01-01")
        self.blog.today += timedelta(days=6)
        self.assertEqual(self.blog.plan()["due"], [])
        with self.assertRaises(ValueError):
            self.blog.observe("guide", "zh", 7, {"clicks": 1})
        self.blog.today += timedelta(days=1)
        self.assertEqual(len(self.blog.plan()["due"]), 2)
        for bad in ({"name": 123}, {"paid": -1}, {"visitors": True}, {}):
            with self.assertRaises(ValueError):
                self.blog.observe("guide", "zh", 7, bad)
        for _ in range(2):
            self.blog.observe("guide", "zh", 7, {"clicks": 0})
        with self.assertRaises(ValueError):
            self.blog.observe("guide", "zh", 7, {"clicks": 1})
        self.assertEqual(self.blog.plan()["due"][0]["locale"], "en")
        self.blog.today += timedelta(days=83)
        self.assertEqual(len(self.blog.plan()["due"]), 5)

    def test_bad_metadata_and_missing_translations(self):
        path = self.draft / "zh.md"
        original = path.read_text()
        for before, after in (("wordCount: 24", "wordCount: 0"), ("Intro", ""),
                              ("2026-01-01", "2026-01-02"), ("/start", "/wrong"),
                              ("/blog/other", "/blog/guide"), ("Intro", "x@example.test")):
            path.write_text(original.replace(before, after))
            with self.assertRaises(ValueError):
                self.blog.check("guide")
        path.write_text(original)
        (self.content / "other/zh.md").unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.blog.check("guide")
        with self.assertRaises(ValueError):
            self.blog.check("../other")
        path.unlink()
        path.symlink_to(self.draft / "en.md")
        with self.assertRaises(ValueError):
            blog.inside(self.blog.drafts, "guide/zh.md")

    def test_cover_attaches_to_all_locales_and_is_part_of_approval(self):
        from PIL import Image
        source = self.site / "art.png"
        self.blog.cfg.update(publicDir="public", coverRequired=True)
        with self.assertRaises(FileNotFoundError):
            self.blog.check("guide")
        # Fixture bytes only. A changed PNG must invalidate the reviewed revision.
        for color in ("blue", "red"):
            Image.new("RGB", (16, 9), color).save(source)
            info = self.blog.cover("guide", source)
            self.assertEqual(info["dimensions"], [16, 9])
            for lang in self.cfg["routes"]:
                self.assertIn("/images/blog/guide.png", (self.draft / f"{lang}.md").read_text())
            if color == "blue":
                old = self.blog.check("guide")[1]
        with self.assertRaisesRegex(ValueError, "Approval"):
            self.blog.stage("guide", old)
        current = self.blog.check("guide")[1]
        dest = self.blog.cover_target("guide")
        self.assertFalse(dest.exists())
        with patch.object(Path, "rename", side_effect=OSError("failed")):
            with self.assertRaises(OSError):
                self.blog.stage("guide", current)
        self.assertFalse(dest.exists())
        dest.write_bytes(b"another image")
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.blog.stage("guide", current)
        self.assertEqual(dest.read_bytes(), b"another image")
        dest.unlink()
        self.blog.stage("guide", current)
        self.assertEqual(dest.read_bytes(), source.read_bytes())
        self.assertCountEqual([f.name for f in (self.content / "guide").iterdir()], ["zh.md", "en.md"])

    def test_cover_validation_and_no_partial_translation(self):
        from PIL import Image
        source = self.site / "art.png"
        before = (self.draft / "en.md").read_bytes()
        source.write_bytes(b"Not an image")
        with self.assertRaises(OSError):
            self.blog.cover("guide", source)
        Image.new("RGB", (9, 16)).save(source)
        with self.assertRaises(ValueError):
            self.blog.cover("guide", source)
        Image.new("RGB", (16, 9)).save(source)
        (self.draft / "zh.md").unlink()
        with self.assertRaises(FileNotFoundError):
            self.blog.cover("guide", source)
        self.assertEqual((self.draft / "en.md").read_bytes(), before)
        self.assertFalse((self.draft / "cover.png").exists())

    def test_search_final_windows_and_manual_observations_are_independent(self):
        from unittest.mock import Mock
        import blog_search as search
        api = Mock()
        api.property = "sc-domain:example.test"
        self.blog.cfg["searchConsole"] = True
        self.assertEqual(self.blog.plan()["search"], {"status": "awaitingFirstReport"})
        self.blog.today = date(2026, 1, 10)
        blog.record(self.blog.state / "other/live.json", {"published": "2026-01-01"})
        self.blog.observe("other", "en", 7, {"paid": 1})
        row = dict(keys=["https://example.test/en/blog/other"], clicks=0.0,
                   impressions=18.0, ctr=0, position=3.25, extra="ignore")
        def pages(start, end, expression, exact=False):
            if not exact:
                return [row, dict(row, keys=["https://example.test/en/blog/other?ref=test"]),
                        dict(row, keys=["https://example.test/en/blog/guide"])]
            self.assertEqual((str(start), str(end)), ("2026-01-01", "2026-01-07"))
            return [row] if expression == row["keys"][0] else []
        api.pages.side_effect = pages
        api.latest.return_value = date(2026, 1, 6)
        with patch.object(search, "SearchConsole", return_value=api) as constructor:
            result = search.run(self.blog)
            self.assertEqual((result["cohorts"], result["pages"]), (0, 1))
            self.assertEqual(search.run(self.blog)["status"], "current")
            constructor.assert_called_once()
            self.blog.today += timedelta(days=1)
            api.latest.return_value = date(2026, 1, 7)
            self.assertEqual(search.run(self.blog)["cohorts"], 2)
            self.blog.today += timedelta(days=1)
            self.assertEqual(search.run(self.blog)["cohorts"], 0)
            report = self.blog.state / "search.json"
            previous = report.read_bytes()
            self.blog.today += timedelta(days=1)
            constructor.side_effect = search.SearchError("offline")
            with self.assertRaises(search.SearchError):
                search.run(self.blog)
            self.assertEqual(report.read_bytes(), previous)
        self.assertNotIn("ignore", report.read_text())
        self.assertEqual(blog.read(report)["startDate"], "2025-12-11")
        path = self.blog.state / "other"
        self.assertEqual(blog.read(path / "en-7.json"), {"paid": 1})
        self.assertEqual(blog.read(path / "en-7.search.json")["clicks"], 0)
        self.assertEqual(blog.read(path / "zh-7.search.json")["status"], "noRows")
        self.assertFalse((path / "en-30.search.json").exists())
        self.assertEqual(self.blog.plan()["search"]["through"], "2026-01-07")
        self.assertEqual(self.blog.plan()["due"][0]["locale"], "zh")

    def test_search_restricts_property_and_request_shape(self):
        import blog_search as search
        with patch.object(search, "connect", return_value=(unittest.mock.Mock(), None)), patch.object(
                search.SearchConsole, "request", side_effect=[None, {"permissionLevel": "siteRestrictedUser"}]):
            api = search.SearchConsole("https://example.test")
        self.assertTrue(api.endpoint.endswith("/https%3A%2F%2Fexample.test%2F"))
        with patch.object(api, "request", return_value={}) as request:
            with self.assertRaises(search.SearchError):
                api.latest(date(2026, 1, 10))
            api.pages(date(2026, 1, 1), date(2026, 1, 7), "https://example.test/blog/a", exact=True)
            body, = request.call_args.args
            self.assertEqual(body["dimensions"], ["page"])
            self.assertEqual(body["aggregationType"], "byPage")
            self.assertEqual(body["dataState"], "final")
            self.assertEqual(body["dimensionFilterGroups"][0]["filters"][0]["operator"], "equals")
        with self.assertRaises(ValueError):
            search.run(self.blog)

    def test_unattended_auth_failure_is_redacted(self):
        import maintenance
        with patch("blog.search_command", return_value=["local"]), patch("subprocess.run") as runner:
            runner.return_value.returncode = 1
            runner.return_value.stderr = "private detail. Run blog.py search --login"
            self.assertEqual(maintenance.refresh_search(), {"status": "retry", "error": "consent"})

    def test_search_distinguishes_api_disabled_from_missing_property(self):
        import blog_search as search
        from unittest.mock import Mock
        response = Mock(status_code=403)
        response.json.return_value = {"error": {
            "message": "private detail", "errors": [{"reason": "forbidden"}],
            "details": [{"reason": "SERVICE_DISABLED"}]}}
        with self.assertRaisesRegex(search.SearchError, "API disabled") as exc:
            search.check_denial(response)
        self.assertNotIn("private detail", str(exc.exception))
        response.json.return_value = {"error": {"errors": [{"reason": "forbidden"}]}}
        self.assertIsNone(search.check_denial(response))
        for reason, expected in (("ACCESS_TOKEN_SCOPE_INSUFFICIENT", "scope missing"),
                                 ("quotaExceeded", "quota exhausted"), ("other", "HTTP 403")):
            response.json.return_value = {"error": {"details": [{"reason": reason}]}}
            with self.assertRaisesRegex(search.SearchError, expected):
                search.check_denial(response)

    def test_missing_properties_are_reported_without_overwriting_a_grant(self):
        import blog_search as search
        from unittest.mock import Mock
        store = Mock()
        with patch.object(search, "connect", return_value=(Mock(), store)), patch.object(
                search.SearchConsole, "request", return_value=None) as lookup:
            with self.assertRaisesRegex(search.SearchError, "sc-domain:example.test or https://example.test/"):
                search.SearchConsole("https://example.test", login=True)
        self.assertEqual(lookup.call_count, 2)
        store.set_password.assert_not_called()

    def test_daily_blog_opt_in_and_duplicate_guards(self):
        root = self.blog.root
        config = blog.read(root / "config.json")
        for tier in ("L0", "L2"):
            config["blog"]["autonomy"] = tier
            (root / "config.json").write_text(json.dumps(config))
            if tier == "L0":
                with self.assertRaises(ValueError):
                    blog.Blog(root)
        self.blog = blog.Blog(root)
        self.blog.today = date(2026, 1, 1)
        self.assertEqual(self.blog.plan()["publishedToday"], [])
        self.blog.stage("guide", self.blog.check("guide")[1])
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            self.blog.stage("another", "unused")
        self.public = True
        self.blog.confirm("guide", "2026-01-01")
        self.assertEqual(self.blog.plan()["publishedToday"], ["guide"])
        with self.assertRaisesRegex(ValueError, "already confirmed"):
            self.blog.stage("another", "unused")
        self.blog.today += timedelta(days=1)
        self.assertEqual(self.blog.plan()["publishedToday"], [])
