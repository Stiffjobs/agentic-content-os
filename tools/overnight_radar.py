#!/usr/bin/env python3
"""Config-driven Overnight Breaking Trend Radar (Google News RSS, stdlib only).

Runs throttled Google News RSS (`when:1d`) queries configured in `config.json`
(`overnightRadar.feeds`) and automatically clusters multi-outlet entities so
breaking launches are detected blindly without guessing product names in advance
and without triggering HTTP 429 rate limits.

Usage:
    python3 tools/overnight_radar.py [--config config.json] [--hours 16] [--json]
"""
from __future__ import annotations

import argparse
import collections
import datetime
import email.utils
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent

STOPWORDS = {
    "meta", "ai", "the", "for", "and", "with", "from", "that", "this", "into",
    "news", "today", "launch", "launches", "release", "releases", "new", "now",
    "over", "after", "more", "your", "will", "says", "said", "about", "google",
    "apple", "tech", "report", "update", "updates", "model", "models", "agent",
    "agents", "personal", "official", "free", "app", "com", "rollout", "api",
}


def load_radar_config(config_path: Path) -> dict:
    data = json.loads(config_path.read_text(encoding="utf-8"))
    return data.get("overnightRadar", {})


def fetch_rss(query: str, locale: str, tz: datetime.timezone, tz_label: str, retries: int = 2) -> list[dict]:
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&{locale}"
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
                    )
                },
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read()
            root = ET.fromstring(raw)
            items = []
            for item in root.findall("./channel/item"):
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_raw = (item.findtext("pubDate") or "").strip()
                source_el = item.find("source")
                source = (source_el.text or "").strip() if source_el is not None else ""
                pub_dt = None
                if pub_raw:
                    try:
                        pub_dt = email.utils.parsedate_to_datetime(pub_raw)
                        if pub_dt.tzinfo is None:
                            pub_dt = pub_dt.replace(tzinfo=datetime.timezone.utc)
                    except Exception:
                        pub_dt = None
                items.append(
                    {
                        "title": title,
                        "source": source,
                        "link": link,
                        "pub_raw": pub_raw,
                        "pub_local": pub_dt.astimezone(tz).strftime(f"%Y-%m-%d %H:%M {tz_label}")
                        if pub_dt
                        else "",
                        "pub_ts": int(pub_dt.timestamp()) if pub_dt else 0,
                    }
                )
            return items
        except Exception as exc:
            last_err = exc
            time.sleep(3.0 * (attempt + 1))
    raise RuntimeError(f"RSS fetch failed for {query[:40]}: {last_err}")


def extract_entities(title: str) -> set[str]:
    clean = re.sub(r"\s*[-|｜]\s*[^-|｜]+$", "", title)
    tokens = set()
    for w in re.findall(r"[A-Za-z][A-Za-z0-9._-]{2,}", clean):
        lw = w.lower()
        if lw not in STOPWORDS:
            tokens.add(lw)
    return tokens


def cluster_breakouts(items: list[dict], min_unique_outlets: int = 2) -> list[dict]:
    entity_items: dict[str, list[dict]] = collections.defaultdict(list)
    for it in items:
        for ent in extract_entities(it.get("title", "")):
            entity_items[ent].append(it)

    clusters = []
    for ent, hits in entity_items.items():
        sources = sorted({h.get("source") or h.get("title", "").split(" - ")[-1] for h in hits})
        if len(sources) >= min_unique_outlets or len(hits) >= max(3, min_unique_outlets):
            hits_sorted = sorted(hits, key=lambda x: x.get("pub_ts", 0), reverse=True)
            times = [h.get("pub_local", "") for h in hits if h.get("pub_local")]
            clusters.append(
                {
                    "entity": ent,
                    "article_count": len(hits),
                    "unique_sources": len(sources),
                    "sources": sources[:8],
                    "earliest_local": min(times, default=""),
                    "latest_local": max(times, default=""),
                    "sample_titles": [
                        f"[{h.get('pub_local', '')}] {h.get('title', '')}" for h in hits_sorted[:5]
                    ],
                }
            )
    clusters.sort(key=lambda c: (c["unique_sources"], c["article_count"]), reverse=True)
    return clusters[:10]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Config-driven overnight breaking trend radar")
    parser.add_argument("--config", type=Path, default=KIT_ROOT / "config.json")
    parser.add_argument("--hours", type=int, default=None, help="Lookback window in hours")
    parser.add_argument("--delay", type=float, default=None, help="Delay in seconds between RSS requests")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args(argv)

    cfg = load_radar_config(args.config)
    hours = args.hours if args.hours is not None else int(cfg.get("lookbackHours", 16))
    delay = args.delay if args.delay is not None else float(cfg.get("delaySeconds", 3.0))
    min_outlets = int(cfg.get("minUniqueOutlets", 3))
    tz_offset = float(cfg.get("timezoneOffsetHours", 0))
    tz_label = str(cfg.get("timezoneLabel", "UTC"))
    tz = datetime.timezone(datetime.timedelta(hours=tz_offset))
    feeds = cfg.get("feeds", [])

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    cutoff_ts = int((now_utc - datetime.timedelta(hours=hours)).timestamp())

    results = {}
    errors = []

    for idx, feed in enumerate(feeds):
        if idx > 0 and delay > 0:
            time.sleep(delay)
        name = feed["name"]
        try:
            items = fetch_rss(feed["query"], feed["locale"], tz, tz_label)
            recent = [it for it in items if it["pub_ts"] >= cutoff_ts]
            recent.sort(key=lambda x: x["pub_ts"], reverse=True)
            results[name] = {
                "total": len(items),
                "recent_count": len(recent),
                "clusters": cluster_breakouts(recent, min_unique_outlets=2),
                "items": recent,
            }
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            results[name] = {"error": str(exc), "total": 0, "recent_count": 0, "clusters": [], "items": []}

    payload = {
        "checked_at": now_utc.astimezone(tz).strftime(f"%Y-%m-%d %H:%M {tz_label}"),
        "lookback_hours": hours,
        "min_breakout_outlets": min_outlets,
        "errors": errors,
        "feeds": {
            k: {
                "total": v["total"],
                "recent_count": v["recent_count"],
                "clusters": v["clusters"],
                "top_items": v["items"][:10],
            }
            for k, v in results.items()
        },
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if not errors else 1

    print(f"=== OVERNIGHT RADAR ({payload['checked_at']}, last {hours}h) ===")
    if errors:
        print("WARNINGS:", "; ".join(errors))
    for name, v in results.items():
        print(f"\n--- {name} ({v['recent_count']} recent / {v['total']} fetched) ---")
        if not v["clusters"]:
            print("  (no multi-outlet clusters)")
        for c in v["clusters"][:5]:
            flag = " [HIGH-SIGNAL BREAKOUT]" if c["unique_sources"] >= min_outlets else ""
            print(
                f"  * {c['entity']}: {c['article_count']} articles across {c['unique_sources']} outlets "
                f"({c['earliest_local']} -> {c['latest_local']}){flag}"
            )
            for s in c["sample_titles"][:3]:
                print(f"      - {s}")

    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
