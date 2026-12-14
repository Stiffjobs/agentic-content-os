#!/usr/bin/env python3
"""Daily local maintenance. The CLI also refreshes explicitly enabled blog search reports."""
import argparse
import datetime as dt
import fcntl
import json
import sqlite3
import subprocess
import sys

import feedback as fb
import opuscar
import rotate_logs


def due(entry, now):
    if not entry or entry.get("error"):
        return True
    last = dt.datetime.fromisoformat(entry["lastSuccess"])
    return (last > now or now - last >= dt.timedelta(days=1)
            or last.astimezone(fb.LOCAL_ZONE).date() != now.astimezone(fb.LOCAL_ZONE).date())


def daily(profile=None, now=None, *, after_review=False, after_post=False):
    fb.require(not after_post or profile, "Supply the Instagram key after a confirmed post")
    if profile:
        platform, _ = fb.profile_store(fb.config(), profile)
        fb.require(platform == "instagram" and profile != "markdown", "Expected an active Instagram profile")
    root = fb.ROOT.resolve()
    path = rotate_logs.checked(root, "state/maintenance.json")
    # Share the rotation lock with manual and post-review runs.
    with open(rotate_logs.__file__, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = now or dt.datetime.now(dt.timezone.utc)
        old = path.read_bytes() if path.exists() else None
        state = json.loads(old) if old else {}
        result = {}
        for key in (["markdown", profile] if profile else ["markdown"]):
            entry = state.get(key, {})
            force = after_review if key == "markdown" else after_post
            if not force and not due(entry, now):
                result[key] = dict(status="current", lastSuccess=entry["lastSuccess"])
                continue
            try:
                if key == "markdown":
                    warnings = []
                    counts = rotate_logs.rotate(root, now.astimezone(fb.LOCAL_ZONE).date(), True, warnings.append)
                    summary = dict(archived=counts, warnings=warnings)
                else:
                    report = opuscar.prune(root, key)
                    summary = {k: report[k] for k in ("freedBytes", "removedEntries", "protected")}
                    summary["prunedProjects"] = len(report["prunedProjects"])
                state[key] = dict(lastSuccess=now.isoformat(), **summary)
                result[key] = dict(status="completed", **state[key])
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
                # Avoid logging raw input, paths or identifiers from exceptions.
                entry.update(error=type(exc).__name__, lastAttempt=now.isoformat())
                state[key] = entry
                result[key] = dict(status="retry", error=entry["error"])
            new = (json.dumps(state, indent=2, sort_keys=True) + "\n").encode()
            rotate_logs.replace(path, old, new)
            old = new
        return result


def refresh_search():
    from blog import search_command
    try:
        run = subprocess.run(search_command(), capture_output=True, text=True, timeout=180)
        if not run.returncode:
            return json.loads(run.stdout)
        error = "consent" if "search --login" in run.stderr else "fetch"
    except (OSError, ValueError, subprocess.TimeoutExpired):
        error = "runtime"
    return dict(status="retry", error=error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", nargs="?", help="Authorized Instagram key. Omit for Markdown only.")
    trigger = parser.add_mutually_exclusive_group()
    trigger.add_argument("--after-review", action="store_true", help="Rotate newly reviewed rows now")
    trigger.add_argument("--after-post", action="store_true", help="Prune newly confirmed projects now")
    args = parser.parse_args()
    try:
        result = daily(args.profile, after_review=args.after_review, after_post=args.after_post)
    except (ValueError, OSError, KeyError, TypeError):
        sys.exit("Check local allowlist, maintenance state and filesystem access")
    if not (args.after_review or args.after_post) and fb.config().get("blog", {}).get("searchConsole") is True:
        result["blogSearch"] = refresh_search()
    print(json.dumps(result, indent=2))
    sys.exit(int(any(item["status"] == "retry" for key, item in result.items() if key != "blogSearch")))
