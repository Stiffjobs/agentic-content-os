"""Read finalized Search Console page totals with a dedicated macOS Keychain grant."""
from datetime import date, datetime, timedelta
import fcntl
import json
import logging
import math
import re
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from blog import Blog, ROOT, SLUG, WINDOWS, inside, read, record, require
from rotate_logs import replace

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
TOKEN = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/webmasters/v3/sites/"
SERVICE = "Agentic Content OS / Search Console"
PACIFIC = ZoneInfo("America/Los_Angeles")


class SearchError(Exception):
    pass


def client_config():
    client = read(Path.home() / ".config/gsc/client_secret.json")["installed"]
    require(client["token_uri"] == TOKEN and client["auth_uri"] in (
                "https://accounts.google.com/o/oauth2/auth", "https://accounts.google.com/o/oauth2/v2/auth"),
            "Expected a Google desktop OAuth client")
    return client


def connect(origin, login=False):
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from keyring.backends.macOS import Keyring

    logging.disable(logging.CRITICAL)
    client = client_config()
    store = Keyring()
    if login:
        flow = InstalledAppFlow.from_client_config({"installed": client}, scopes=[SCOPE],
                                                    autogenerate_code_verifier=True)
        creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=600,
                                      authorization_prompt_message=None, prompt="consent",
                                      success_message="Google 回應已收到。請回到 Content OS 確認讀取結果。")
        if not creds.refresh_token or not creds.has_scopes([SCOPE]):
            raise SearchError("Read-only offline access was not granted")
    else:
        refresh = store.get_password(SERVICE, origin)
        if not refresh:
            raise SearchError("Google consent required. Run blog.py search --login")
        creds = Credentials(None, refresh_token=refresh, token_uri=TOKEN,
                            client_id=client["client_id"], client_secret=client["client_secret"],
                            scopes=[SCOPE])
        creds.refresh(Request())
    return creds, store


def check_denial(response):
    # Only report known reasons. Google's raw messages can contain account details.
    if response.status_code != 403:
        return
    error = response.json().get("error", {})
    causes = {item.get("reason") for key in ("errors", "details") for item in error.get(key, [])}
    if causes & {"accessNotConfigured", "SERVICE_DISABLED"}:
        raise SearchError("Search Console API disabled in the OAuth project")
    if causes & {"insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}:
        raise SearchError("Search Console scope missing. Run blog.py search --login")
    if causes & {"rateLimitExceeded", "quotaExceeded", "userRateLimitExceeded", "dailyLimitExceeded"}:
        raise SearchError("Search Console quota exhausted. Retry later.")
    if not causes & {"forbidden", "insufficientSitePermission", "insufficientSitePermissions"}:
        raise SearchError("Google denied this request (HTTP 403). Check API access policies.")


class SearchConsole:
    def __init__(self, origin, login=False):
        creds, store = connect(origin, login)
        self.token = creds.token
        sites = ("sc-domain:" + origin.removeprefix("https://"), origin + "/")
        for site in sites:
            self.endpoint = API + quote(site, safe="")
            result = self.request()
            if result and result.get("permissionLevel") in ("siteOwner", "siteFullUser", "siteRestrictedUser"):
                if login:
                    store.set_password(SERVICE, origin, creds.refresh_token)
                self.property = site
                return
        raise SearchError(f"No readable Search Console property for {sites[0]} or {sites[1]}. "
                          "Check the signed-in account in Search Console > Settings > Users and permissions.")

    def request(self, body=None):
        import requests
        url = self.endpoint + ("/searchAnalytics/query" if body else "")
        response = requests.request("POST" if body else "GET", url, json=body, timeout=25,
                                    headers={"Authorization": "Bearer " + self.token}, allow_redirects=False)
        check_denial(response)
        if not body and response.status_code in (403, 404):
            return None
        if response.status_code != 200:
            raise SearchError(f"Search Console HTTP {response.status_code}")
        return response.json()

    def latest(self, today):
        # The site-wide date query is only a freshness check. Store no site-wide metrics.
        yesterday = today - timedelta(days=1)
        start = yesterday - timedelta(days=13)
        result = self.request(dict(startDate=str(start), endDate=str(yesterday), type="web",
                                   dataState="final", dimensions=["date"]))
        dates = [date.fromisoformat(row["keys"][0]) for row in result.get("rows", [])]
        if not dates or not start <= max(dates) <= yesterday:
            raise SearchError("No recent finalized reporting date. Retry later.")
        return max(dates)

    def pages(self, start, end, expression, exact=False):
        criteria = dict(dimension="page", operator="equals" if exact else "includingRegex",
                        expression=expression)
        result = self.request(dict(startDate=str(start), endDate=str(end), dataState="final",
                                   type="web", dimensions=["page"], aggregationType="byPage",
                                   dimensionFilterGroups=[dict(filters=[criteria])], rowLimit=25000))
        rows = result.get("rows", [])
        require(len(rows) < 25000, "Truncated page report")
        return rows


def metrics(row):
    values = {}
    for k in ("clicks", "impressions", "ctr", "position"):
        v = row[k]
        require(type(v) in (int, float) and math.isfinite(v) and v >= 0, "Invalid search metrics")
        if k in ("clicks", "impressions"):
            require(int(v) == v, "Non-integral search count")
            v = int(v)
        values[k] = v
    require(values["ctr"] <= 1, "Invalid click-through rate")
    return values


def collect(blog, api, today):
    latest = api.latest(today)
    output = inside(blog.state, "search.json")
    previous = output.read_bytes() if output.exists() else None
    if previous and json.loads(previous)["endDate"] > str(latest):
        raise SearchError("Google returned an older reporting date. Previous report retained.")
    origin = blog.cfg["origin"]
    prefixes = {origin + base + "/": lang for lang, base in blog.routes.items()}
    # Only local article slugs and recognized locale paths survive the API response.
    pattern = "^(" + "|".join(re.escape(p) for p in prefixes) + ")" + SLUG + "$"
    start = latest - timedelta(days=27)
    pages = []
    for row in api.pages(start, latest, pattern):
        url, = row["keys"]
        match = re.fullmatch(pattern, url)
        if not match:
            continue
        lang, slug = prefixes[match[1]], url.rsplit("/", 1)[1]
        if inside(blog.content, f"{slug}/{lang}.md").is_file():
            pages.append(dict(slug=slug, locale=lang, **metrics(row)))
    collected = 0
    for path in sorted(blog.state.glob("*/live.json")):
        slug = path.parent.name
        require(re.fullmatch(SLUG, slug), "Unexpected release path")
        published = date.fromisoformat(read(inside(blog.state, path))["published"])
        for days in WINDOWS:
            end = published + timedelta(days=days - 1)
            if end > latest or end >= blog.today:
                continue
            for prefix, lang in prefixes.items():
                dest = inside(blog.state, f"{slug}/{lang}-{days}.search.json")
                if dest.exists():
                    continue
                url = prefix + slug
                rows = api.pages(published, end, url, exact=True)
                require(not rows or (len(rows) == 1 and rows[0]["keys"] == [url]), "Unexpected page")
                result = metrics(rows[0]) if rows else {"status": "noRows"}
                record(dest, dict(startDate=str(published), endDate=str(end), timezone=PACIFIC.key,
                                  property=api.property, **result))
                collected += 1
    report = dict(asOf=str(blog.today), property=api.property, timezone=PACIFIC.key,
                  startDate=str(start), endDate=str(latest), pages=pages)
    replace(output, previous,
            (json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    return dict(status="completed", through=str(latest), pages=len(pages), cohorts=collected)


def run(blog, login=False):
    require(blog.cfg.get("searchConsole") is True, "Search Console disabled")
    with (blog.root / "config.json").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        report = inside(blog.state, "search.json")
        if not login and report.exists() and read(report).get("asOf") == str(blog.today):
            return dict(status="current", through=read(report)["endDate"])
        api = SearchConsole(blog.cfg["origin"], login=login)
        return collect(blog, api, datetime.now(PACIFIC).date())


if __name__ == "__main__":
    import argparse
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--login", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(run(Blog(ROOT), args.login)))
    except SearchError as exc:
        sys.exit(str(exc))
    except Exception as exc:
        # OAuth failures can contain credentials, callback URLs or account details.
        if type(exc).__name__ in ("RefreshError", "AccessDeniedError", "WSGITimeoutError"):
            sys.exit("Google authorization failed or expired. Run blog.py search --login")
        sys.exit(f"Search Console unavailable ({type(exc).__name__})")
