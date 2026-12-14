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
