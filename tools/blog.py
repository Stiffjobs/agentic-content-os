#!/usr/bin/env python3
"""Opt-in Git blog workflow. Only stage writes site files. Never commits or deploys."""
import argparse
from datetime import date, datetime, timedelta
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zoneinfo import ZoneInfo

from policy_engine import check_zero_pii
from rotate_logs import replace

ROOT = Path(__file__).resolve().parents[1]
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
WINDOWS = (7, 30, 90)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inside(root, name):
    path = root / name
    require(path.resolve() == path and path.is_relative_to(root) and path != root,
            "Unsafe path or symlink")
    return path


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def record(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        require(read(path) == data, "Conflicting observation. Reconcile the original first.")
        return
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, sort_keys=True)
        f.write("\n")


class Page(HTMLParser):
    """A missing post can return HTTP 200 with a localized not-found heading."""
    canonical = None
    heading = ""
    in_heading = False

    def handle_starttag(self, tag, attrs):
        if tag == "h1":
            self.in_heading = True
        if tag == "link" and dict(attrs).get("rel") == "canonical":
            self.canonical = dict(attrs).get("href")

    def handle_endtag(self, tag):
        if tag == "h1":
            self.in_heading = False

    def handle_data(self, data):
        if self.in_heading:
            self.heading += data


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    page = Page()
    try:
        request = Request(url, headers={"User-Agent": "AgenticContentOS/1.0 (blog link check)"})
        with build_opener(NoRedirect).open(request, timeout=12) as response:
            require(response.status == 200, f"Unexpected HTTP status at {url}")
            page.feed(response.read().decode())
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    return page


def article(text):
    check_zero_pii(text, "blog copy")
    match = re.fullmatch(r"---\n(.+?)\n---\n(.+)", text, re.S)
    require(match, "Missing frontmatter or body")
    meta = {}
    for line in match[1].splitlines():
        key, sep, value = line.partition(":")
        require(sep and key not in meta, "Invalid or duplicate metadata key")
        value = value.strip()
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        meta[key] = value
    for key in ("title", "excerpt", "publishedAt", "wordCount"):
        require(meta.get(key, "").strip(), f"Missing {key}")
    require(date.fromisoformat(meta["publishedAt"]).isoformat() == meta["publishedAt"], "Use YYYY-MM-DD")
    require(re.fullmatch("[1-9][0-9]*", meta["wordCount"]), "Invalid wordCount")
    body = match[2]
    require(re.search(r"^## \S", body, re.M), "Missing section heading")
    return meta, body


def cover_png(data):
    try:
        from PIL import Image
    except ImportError:
        raise ValueError("Install Pillow to validate covers") from None
    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        require(im.width > im.height, "Use a landscape PNG cover")
        im.verify()
    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        im.load()
        return [im.width, im.height]


def search_command(login=False):
    python = Path.home() / ".local/share/agentic-content-os/blog-search/bin/python"
    require(python.is_file(), "Install the blog search environment per workflow 07")
    return [str(python), "-B", str(ROOT / "tools/blog_search.py")] + (["--login"] if login else [])


class Blog:
    def __init__(self, root):
        config = read(root / "config.json")
        self.cfg = cfg = config["blog"]
        require(cfg["autonomy"] in ("L1", "L2"), "Expected explicit blog L1 or L2 authorization")
        self.today = datetime.now(ZoneInfo(config["timezone"])).date()
        self.metric = config["northStar"]["metric"]
        self.root = root
        site = Path(cfg["siteRoot"]).expanduser()
        require(site.is_absolute(), "Use an absolute local site path")
        self.site = site.resolve(strict=True)
        require(not self.site.is_relative_to(root / "drafts"), "Keep the site outside drafts")
        self.content = inside(self.site, cfg["contentDir"])
        require(self.content.is_dir(), "Missing blog content directory")
        self.drafts = inside(root, "drafts/blog")
        self.state = inside(root, "state/blog")
        require(not self.drafts.is_relative_to(self.content), "Drafts would enter the site build")
        self.routes = cfg["routes"]
        require(re.fullmatch(r"(/[a-z0-9-]+)+", cfg["cta"]), "Invalid CTA path")
        require(self.routes and re.fullmatch(r"https://[a-zA-Z0-9.-]+", cfg["origin"]), "Invalid site")
        for lang, route in self.routes.items():
            require(re.fullmatch(SLUG, lang) and re.fullmatch(r"(/[a-z0-9-]+)+", route), "Invalid route")

    def plan(self):
        drafts = sorted(p.name for p in self.drafts.glob("*") if p.is_dir() and re.fullmatch(SLUG, p.name))
        backlog = inside(self.site, self.cfg["backlog"]).read_text()
        topics = re.findall(r"^- \[ \] [^`\n]*`(" + SLUG + r")`", backlog, re.M)
        queue = [s for s in dict.fromkeys(topics) if s not in drafts and not (self.content / s).exists()
                 and not (self.state / s / "live.json").exists()]
        due, handoff, pending, published_today = [], [], [], []
        for slug in drafts:
            if not (self.state / slug / "live.json").exists():
                (handoff if (self.content / slug).exists() else pending).append(slug)
        for path in sorted(self.state.glob("*/live.json")):
            start = date.fromisoformat(read(inside(self.state, path))["published"])
            if start == self.today:
                published_today.append(path.parent.name)
            for days in WINDOWS:
                when = start + timedelta(days=days)
                for lang in self.routes:
                    if when <= self.today and not (path.parent / f"{lang}-{days}.json").exists():
                        due.append(dict(slug=path.parent.name, locale=lang, days=days, due=str(when)))
        plan = dict(metric=self.metric, drafts=pending, verifyHandoff=handoff, backlog=queue, due=due)
        if self.cfg["autonomy"] == "L2":
            plan["publishedToday"] = published_today
        if self.cfg.get("searchConsole") is True:
            report = inside(self.state, "search.json")
            latest = read(report) if report.exists() else {}
            plan["search"] = (dict(status="current" if latest["asOf"] == str(self.today) else "stale",
                                   asOf=latest["asOf"], through=latest["endDate"], pages=len(latest["pages"]))
                              if latest else dict(status="awaitingFirstReport"))
        return plan

    def verify(self, slug, lang, title=None):
        url = self.cfg["origin"] + self.routes[lang] + "/" + slug
        page = fetch(url)
        if title is None:
            require(page is None or (not page.canonical and page.heading.strip() == self.cfg.get(
                "notFoundHeadings", {}).get(lang, None)), f"Existing or ambiguous page at {url}")
        else:
            require(page and page.canonical == url and page.heading.strip() == title, f"Unverified page at {url}")

    def cover(self, slug, source):
        require(re.fullmatch(SLUG, slug) and not inside(self.content, slug).exists(), "Expected a new slug")
        image = source.read_bytes()
        size = cover_png(image)
        dest = inside(self.drafts, f"{slug}/cover.png")
        url = f"/images/blog/{slug}.png"
        changes = []
        for lang in self.routes:
            path = inside(self.drafts, f"{slug}/{lang}.md")
            old = path.read_bytes()
            text = old.decode()
            meta, _ = article(text)
            require(meta.get("coverImage", "") in ("", url), "Review existing cover before replacing it")
            head, body = text[4:].split("\n---\n", 1)
            line = f"coverImage: '{url}'"
            if "coverImage" in meta:
                head = re.sub(r"^coverImage:.*$", line, head, flags=re.M)
            else:
                head += "\n" + line
            changes.append((path, old, f"---\n{head}\n---\n{body}".encode()))
        changes.insert(0, (dest, dest.read_bytes() if dest.exists() else None, image))
        done = []
        try:
            for path, old, new in changes:
                if old != new:
                    replace(path, old, new)
                    done.append((path, old, new))
        except BaseException:
            for path, old, new in reversed(done):
                if old is None and path.read_bytes() == new:
                    path.unlink()
                elif old is not None:
                    replace(path, new, old)
            raise
        return dict(coverImage=url, dimensions=size, sha256=sha256(image).hexdigest())

    def cover_target(self, slug):
        public = inside(self.site, self.cfg["publicDir"])
        return inside(public, f"images/blog/{slug}.png")

    def check(self, slug, online=False, live=False):
        require(re.fullmatch(SLUG, slug), "Invalid slug")
        target = inside(self.content, slug)
        if not live:
            require(not target.exists() and not inside(self.state, slug + "/live.json").exists(),
                    "Slug already present. Review the existing article.")
        files, dates = {}, set()
        digest = sha256(json.dumps([str(target), self.cfg], sort_keys=True).encode())
        draft_cover = inside(self.drafts, f"{slug}/cover.png")
        managed = self.cfg.get("coverRequired") or draft_cover.exists()
        if managed:
            image = draft_cover.read_bytes()
            cover_png(image)
            digest.update(sha256(image).digest())
            dest = self.cover_target(slug)
            if live or dest.exists():
                require(dest.read_bytes() == image, "Conflicting public cover")
            if online and live:
                request = Request(self.cfg["origin"] + f"/images/blog/{slug}.png",
                                  headers={"User-Agent": "AgenticContentOS/1.0 (blog link check)"})
                with build_opener(NoRedirect).open(request, timeout=12) as response:
                    require(response.status == 200 and response.read(len(image) + 1) == image,
                            "Deployed cover differs from reviewed file")
        for lang in sorted(self.routes):
            path = inside(self.drafts, f"{slug}/{lang}.md")
            text = path.read_text(encoding="utf8")
            meta, body = article(text)
            dates.add(meta["publishedAt"])
            if managed:
                require(meta.get("coverImage") == f"/images/blog/{slug}.png", "Cover mismatch across locales")
            elif meta.get("coverImage"):
                image = meta["coverImage"]
                require(image.startswith("/") and inside(self.site, self.cfg["publicDir"] + image).is_file(),
                        "Missing local cover")
            links = set(re.findall(r"\]\(([^)]+)\)", body))
            related = {v[6:] for v in links if v.startswith("/blog/")}
            require(len(related) >= self.cfg["minRelated"] and slug not in related, "Check related posts")
            require(self.cfg["cta"] in links, "Missing CTA")
            require(links == {self.cfg["cta"]} | {"/blog/" + x for x in related},
                    "Only verified related articles and the configured CTA are supported")
            for other in related:
                require(re.fullmatch(SLUG, other), "Invalid related slug")
                for locale in self.routes:
                    require(inside(self.content, f"{other}/{locale}.md").is_file(), "Incomplete related post")
                if online:
                    raw = inside(self.content, f"{other}/{lang}.md").read_text()
                    title = re.search(r"^title: (.+)$", raw, re.M)
                    require(title, "Missing related title")
                    self.verify(other, lang, title[1].strip().strip("\"'"))
            if live:
                require(inside(target, path.name).read_text() == text, "Local handoff differs from draft")
            if online:
                self.verify(slug, lang, meta["title"] if live else None)
            files[path.name] = text
            digest.update(path.name.encode() + b"\0" + text.encode() + b"\0")
        require(len(dates) == 1, "Mismatched publication dates")
        if online:
            page = fetch(self.cfg["origin"] + self.cfg["cta"])
            require(page and page.heading.strip() and
                    page.heading.strip() not in self.cfg.get("notFoundHeadings", {}).values(), "CTA unavailable")
        lint = next((self.root / "tools" / n for n in ("lint_copy.py", "check_traditional.py")
                     if (self.root / "tools" / n).exists()), None)
        require(lint, "Missing local copy gate")
        subprocess.run([sys.executable, str(lint), *(self.drafts / slug / n for n in files)],
                       cwd=self.root, check=True, stdout=sys.stderr)
        require(all(inside(self.drafts, f"{slug}/{name}").read_text() == text for name, text in files.items()),
                "Draft changed during validation")
        if managed:
            files["cover.png"] = image
        return files, digest.hexdigest(), dates.pop()

    def stage(self, slug, approved):
        if self.cfg["autonomy"] == "L2":
            plan = self.plan()
            require(not plan["publishedToday"], "Daily article already confirmed")
            require(not plan["verifyHandoff"], "Reconcile previous handoff first")
        files, digest, published = self.check(slug, online=True)
        require(approved == digest, "Approval does not match this revision")
        require(published == str(self.today), "Set the local release date and review again")
        # Build outside the site's Markdown glob. Rename the complete directory together.
        with tempfile.TemporaryDirectory(dir=self.content.parent) as tmp:
            batch = Path(tmp) / slug
            batch.mkdir()
            image = files.pop("cover.png", None)
            for name, text in files.items():
                (batch / name).write_text(text, encoding="utf8")
            target = inside(self.content, slug)
            require(not target.exists(), "Concurrent handoff")
            if image is None:
                batch.rename(target)
            else:
                dest = self.cover_target(slug)
                dest.parent.mkdir(parents=True, exist_ok=True)
                asset = Path(tmp) / "cover.png"
                asset.write_bytes(image)
                created = False
                try:
                    if dest.exists():
                        require(dest.read_bytes() == image, "Cover changed during handoff")
                    else:
                        os.link(asset, dest)
                        created = True
                    batch.rename(target)
                except BaseException:
                    if created and dest.exists() and asset.samefile(dest):
                        dest.unlink()
                    raise
        return dict(localHandoff=slug, deployed=False)

    def confirm(self, slug, published):
        _, digest, _ = self.check(slug, online=True, live=True)
        actual = date.fromisoformat(published)
        require(str(actual) == published and actual <= self.today, "Use the actual release date (YYYY-MM-DD)")
        record(inside(self.state, slug + "/live.json"), dict(published=published, sha256=digest))
        return dict(confirmed=slug, published=published)

    def observe(self, slug, lang, days, values):
        require(re.fullmatch(SLUG, slug) and lang in self.routes and days in WINDOWS, "Invalid cohort")
        start = date.fromisoformat(read(inside(self.state, slug + "/live.json"))["published"])
        require(start + timedelta(days=days) <= self.today, "Window still open")
        keys = {"impressions", "clicks", "visitors", "activations", "trials", "paid"}
        require(isinstance(values, dict) and values and values.keys() <= keys and
                all(type(v) is int and v >= 0 for v in values.values()), "Use aggregate counts only")
        record(inside(self.state, f"{slug}/{lang}-{days}.json"), values)
        return dict(slug=slug, locale=lang, days=days, counts=values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("plan")
    commands.add_parser("search").add_argument("--login", action="store_true")
    for action in ("cover", "check", "stage", "confirm", "observe"):
        cmd = commands.add_parser(action)
        cmd.add_argument("slug")
        if action == "cover":
            cmd.add_argument("png", type=Path)
        elif action == "check":
            cmd.add_argument("--online", action="store_true")
        elif action == "stage":
            cmd.add_argument("--approved-sha256", required=True)
        elif action == "confirm":
            cmd.add_argument("--published", required=True)
        else:
            cmd.add_argument("locale")
            cmd.add_argument("days", type=int, choices=WINDOWS)
            cmd.add_argument("counts", type=json.loads)
    args = parser.parse_args()
    if "blog" not in read(ROOT / "config.json"):
        if args.action == "plan":
            print('{"enabled": false}')
            return
        parser.error("Blog is disabled")
    try:
        blog = Blog(ROOT)
        if args.action == "plan":
            result = blog.plan()
        elif args.action == "search":
            require(blog.cfg.get("searchConsole") is True, "Search Console is disabled")
            sys.exit(subprocess.call(search_command(args.login)))
        elif args.action == "cover":
            result = blog.cover(args.slug, args.png)
        elif args.action == "check":
            _, digest, day = blog.check(args.slug, args.online)
            result = dict(slug=args.slug, sha256=digest, proposedDate=day, online=args.online)
        elif args.action == "stage":
            result = blog.stage(args.slug, args.approved_sha256)
        elif args.action == "confirm":
            result = blog.confirm(args.slug, args.published)
        else:
            result = blog.observe(args.slug, args.locale, args.days, args.counts)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
