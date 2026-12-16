#!/usr/bin/env python3
"""Record confirmed social actions and compare one change for the next run."""

from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing, redirect_stdout
import datetime as dt
import json
from pathlib import Path
import re
import sqlite3
import sys

import brand_policy as brand
import creative_learning as creative
import opuscar
import presenter

from policy_engine import get_breaker_config, check_zero_pii, is_breaker_active, is_in_cooldown, load_state

ROOT = Path(__file__).resolve().parents[1]
LOCAL_ZONE = brand.TIMEZONE
KINDS = ("scan", "reply", "post")
OWN = ("own", "warm")
MEASURES = {"responses", "qualified", "negative"}
OPTIONAL = {"author", "activations", "conversions", "dms", "saves", "shares", "likes"}
PULL_FIELDS = ("responses", "qualified", "shares", "saves", "dms", "activations", "conversions")

class FeedbackError(ValueError):
    pass


def require(valid, message):
    if not valid:
        raise FeedbackError(message)


def check_choice(row, cfg, state, platform, planning=False):
    policy = cfg["feedback"]
    kind = row.get("kind")
    require(kind in KINDS, "Expected scan, reply or post")
    fields = {"topic": policy["topics"], "persona": state["arms"]["personas"]}
    if kind != "post":
        require(platform == "threads", "Only Threads patrol is enabled")
    if kind == "scan":
        fields["source"] = policy["sources"]
    elif kind == "reply":
        fields.update(
            source=[*policy["sources"], *OWN],
            target=policy["styles"],
            freshness=["fresh", "active", "older"],
            length=["short", "medium", "long"],
            close=["answer", "question"],
            style=policy["styles"].get(row.get("target"), []),
        )
    else:
        scenario = row.get("scenario")
        families = cfg["scoring"]["scenarioHookFamilies"]
        fields.update(
            scenario=families,
            format=policy["formats"][platform],
            presentation=policy["presentation"].get(scenario, []),
            hook=families.get(scenario, []) if planning else {"other"}.union(*families.values()),
        )
        creative.validate_tags(row, platform)
        if "motion" in row:
            require(platform == "instagram" and row.get("format") == "voiced_reel",
                    "Opuscar requires an organic voiced Reel")
            fields["motion"] = opuscar.FAMILY
        for tag in {"formula", *creative.REEL} & row.keys():
            fields[tag] = (row[tag],)
    require(row.keys() == {"kind", *fields}, "Expected only kind and " + ", ".join(fields))
    for field, allowed in fields.items():
        require(isinstance(row[field], str) and row[field] in allowed, f"Invalid {field}")
    if kind == "reply" and brand.SEPARATE_TARGETS:
        expected = {"own_post": "own", "warm_followup": "warm"}.get(row["target"])
        require(row["source"] == expected if expected else row["source"] not in OWN, "Mismatched reply source")
    if planning:
        if brand.SHORT_FRESH_ONLY and kind == "reply" and row["source"] not in OWN:
            require(row["freshness"] in ("fresh", "active") and row["length"] != "long",
                    "Cold replies require a fresh brand-owner question and concise copy")
        channel = brand.CHANNELS.get(row.get("format")) if kind == "post" else "threads_patrol"
        arms = state["arms"]
        for arm in (arms["personas"][row["persona"]], arms["channels"].get(channel, {})):
            require(
                not is_in_cooldown(arm, dt.datetime.now(LOCAL_ZONE).date()) and arm.get("status") != "GRAVEYARD",
                "Remove blocked choices before planning",
            )
        if kind == "post":
            require(row["hook"] != "imperative_stop" or scenario == "safety_trap", "Unsafe hook context")
            require(not is_breaker_active(state) or row["format"] == "plain_text", "Breaker active")


def check_counts(row, fields):
    for key in fields:
        require(type(row.get(key)) is int and 0 <= row[key] <= 1_000_000_000, f"Invalid count for {key}")


def timestamp(value):
    at = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(at.tzinfo and not at.microsecond, "Use original timestamp with UTC offset and whole seconds")
    return at.astimezone(dt.timezone.utc)


def record(db, batch, cfg, state, platform, correct, now, reel=None):
    changed = 0
    with db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS events (kind TEXT, at TEXT, slot INTEGER, hours INTEGER, "
            "data TEXT, PRIMARY KEY(kind, at, slot, hours))"
        )
        db.execute("BEGIN IMMEDIATE")
        # Upgrade pre-slot stores transactionally, preserving actions and both observation windows.
        if "slot" not in {c[1] for c in db.execute("PRAGMA table_info(events)")}:
            db.execute("ALTER TABLE events RENAME TO old_events")
            db.execute("CREATE TABLE events (kind TEXT, at TEXT, slot INTEGER, hours INTEGER, "
                       "data TEXT, PRIMARY KEY(kind, at, slot, hours))")
            db.execute("INSERT INTO events SELECT kind, at, 0, hours, data FROM old_events")
            db.execute("DROP TABLE old_events")
        for raw in batch:
            require(isinstance(raw, dict), "Expected a JSON object")
            row = raw.copy()
            kind = row.get("kind")
            at = timestamp(row.pop("at"))
            slot = row.pop("slot", 0)
            require(type(slot) is int and 0 <= slot < 100, "Use slot 0 to 99")
            if "moveTo" in row:
                require(
                    correct and row.keys() == {"kind", "moveTo"} and kind in KINDS,
                    "Use --correct with only kind, at and moveTo",
                )
                target = timestamp(row["moveTo"])
                latest = db.execute(
                    "SELECT MAX(hours) FROM events WHERE kind=? AND at=? AND slot=?", (kind, at.isoformat(), slot)
                ).fetchone()[0]
                require(
                    latest is not None and target + dt.timedelta(hours=latest) <= now,
                    "Missing action or incomplete window at corrected time",
                )
                require(
                    not db.execute(
                        "SELECT 1 FROM events WHERE kind=? AND at=? AND slot=?", (kind, target.isoformat(), slot)
                    ).fetchone(),
                    "Destination already exists",
                )
                db.execute(
                    "UPDATE events SET at=? WHERE kind=? AND at=? AND slot=?", (target.isoformat(), kind, at.isoformat(), slot)
                )
                if kind == "post" and db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='reel_publications'").fetchone():
                    db.execute("UPDATE reel_publications SET at=? WHERE at=? AND slot=?",
                               (target.isoformat(), at.isoformat(), slot))
                changed += 1
                continue
            hours = row.pop("hours", 0)
            require(type(hours) is int and hours in (0, 24, 48), "Use 24 or 48 for snapshots")
            require(at + dt.timedelta(hours=hours) <= now, "Window has not elapsed")
            if hours:
                require(kind in ("reply", "post"), "Only posts and replies have outcomes")
                require(
                    db.execute(
                        "SELECT 1 FROM events WHERE kind=? AND at=? AND slot=? AND hours=0", (kind, at.isoformat(), slot)
                    ).fetchone(),
                    "Record the confirmed action first",
                )
                row.pop("kind")
                required = MEASURES | ({"views"} if kind == "post" else set())
                allowed = required | OPTIONAL | (creative.COUNTERS if kind == "post" else set())
                require(required <= row.keys() <= allowed, "Missing or unknown outcome metric")
                check_counts(row, row)
                creative.validate_counts(row, platform)
                require(row.get("author", 0) <= row["responses"], "Author responses exceed responses")
                require(row["qualified"] <= row["responses"], "Qualified replies exceed responses")
            else:
                choice = row.copy()
                if kind == "post" and "prediction" in choice:
                    creative.validate_prediction(choice.pop("prediction"))
                if kind == "scan":
                    check_counts(row, ["seen", "eligible"])
                    require(choice.pop("eligible") <= choice.pop("seen"), "Eligible exceeds seen")
                check_choice(choice, cfg, state, platform)
            key = (kind, at.isoformat(), slot, hours)
            value = json.dumps(row, sort_keys=True)
            old = db.execute("SELECT data FROM events WHERE kind=? AND at=? AND slot=? AND hours=?", key).fetchone()
            if old:
                if old[0] == value:
                    continue
                require(correct, "Conflicting snapshot. Verify the source before using --correct")
            db.execute("INSERT OR REPLACE INTO events VALUES (?,?,?,?,?)", (*key, value))
            changed += 1
        if reel:
            # Also bind on an idempotent replay after delivery reconciliation.
            opuscar.bind_publication(db, reel, now)
    return {"changed": changed}


def load_events(path, cutoff, post_cutoff):
    if not path.exists() or path.stat().st_size == 0:
        return [], {}
    events = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        totals = dict(db.execute("SELECT kind, COUNT(*) FROM events WHERE hours=0 GROUP BY kind"))
        slot_col = "slot" if "slot" in {c[1] for c in db.execute("PRAGMA table_info(events)")} else "0 AS slot"
        for kind, at, slot, hours, data in db.execute(
            f"SELECT kind, at, {slot_col}, hours, data FROM events WHERE (kind='post' AND at>=?) OR (kind!='post' AND at>=?) ORDER BY at, slot, hours",
            (post_cutoff.isoformat(), cutoff.isoformat()),
        ):
            if hours == 0:
                events[kind, at, slot] = dict(
                    json.loads(data), at=at, slot=slot, day=dt.datetime.fromisoformat(at).astimezone(LOCAL_ZONE).date()
                )
            else:
                events[kind, at, slot][hours] = json.loads(data)
    return list(events.values()), totals


def positive(metrics):
    return any(metrics.get(k) for k in ("qualified", "dms", "activations", "conversions"))


def cold_budget(events, cfg, now, pause_until=None):
    limits = cfg["coldReplies"]
    days = defaultdict(list)
    for row in events:
        if row["kind"] == "reply" and row["source"] not in OWN:
            days[row["day"]].append(row)
    cap = limits["start"]
    step = limits["step"]
    reason = brand.START_REASON
    tails = []
    last_growth_from = None
    pause = False
    for batch in days.values():
        if any(r.get(48, r.get(24, {})).get("negative") for r in batch):
            pause |= any(48 not in r and r.get(24, {}).get("negative") for r in batch)
            cap = max(limits["min"], cap - step)
            reason = "negative_feedback"
            tails.clear()
            last_growth_from = None
            continue
        missing = [r for r in batch if 48 not in r]
        if missing:
            if any(now - dt.datetime.fromisoformat(r["at"]) >= dt.timedelta(hours=48) for r in missing):
                cap = last_growth_from or cap
                reason = "measure_missing_replies"
                tails.clear()
                last_growth_from = None
            continue
        if len(batch) < cap:
            continue
        tails.append(batch)
        if len(tails) < cfg["minDays"]:
            continue
        size = min(map(len, tails))
        outcomes = [[r[48] for r in b[max(0, size - step) : size]] for b in tails]
        if brand.REQUIRE_RECOVERY_SIGNAL:
            grow = all(any(positive(m) or m.get("author") or m.get("likes") for m in tail)
                       for tail in outcomes) and any(
                m.get("author") or m.get("likes") for tail in outcomes for m in tail
            )
            baseline = cap
        else:
            grow = all(any(positive(m) for m in tail) for tail in outcomes)
            baseline = size
        if grow:
            last_growth_from = cap
            cap = min(limits["max"], baseline + step)
            reason = "qualified_tail"
        elif not any(positive(m) or m["responses"] or (brand.REQUIRE_RECOVERY_SIGNAL and m.get("likes")) for tail in outcomes for m in tail):
            cap = max(limits["min"], cap - step)
            last_growth_from = None
            reason = "silent_tail"
        else:
            reason = "mixed_tail"
            last_growth_from = None
        tails.clear()
    # Union today's historic sends with tagged actions. Never train on inferred outcomes.
    today = now.astimezone(LOCAL_ZONE).date()
    sent_keys = {(timestamp(r["at"]), r["slot"]) for r in days[today]}
    recent = [timestamp(r["at"]) for r in events if r["kind"] == "reply"]
    ledger = ROOT / "state" / "patrol_log.jsonl"
    if ledger.exists():
        slots = defaultdict(int)
        with ledger.open() as stream:
            for line in stream:
                if not line.strip():
                    continue
                item = json.loads(line)
                if item["account"] != "official":
                    continue
                ts = dt.datetime.fromisoformat(item["sentAt"].replace("Z", "+00:00")).replace(microsecond=0)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=LOCAL_ZONE)
                ts = ts.astimezone(dt.timezone.utc)
                recent.append(ts)
                slot = slots[ts]
                slots[ts] += 1
                if ts.astimezone(LOCAL_ZONE).date() == today and item["targetType"] not in ("own_post", "warm_followup"):
                    sent_keys.add((ts, slot))
    if pause_until and timestamp(pause_until) > now:
        pause = True
        reason = "patrol_pause"
    sent = len(sent_keys)
    next_send = max(recent) + dt.timedelta(seconds=limits.get("spacingSeconds", 0)) if recent else None
    return dict(
        cap=cap,
        sent=sent,
        waitUntil=next_send.isoformat() if next_send and next_send > now else None,
        remaining=0 if pause else max(0, cap - sent),
        reason=reason,
        paused=pause,
        pauseUntil=pause_until if reason == "patrol_pause" else None,
        daysTowardReview=len(tails),
    )


def summarize(rows, policy, weights):
    n = len(rows)
    days = len({r["day"] for r in rows})
    summary = dict(n=n, days=days, ready=n >= policy["minTrials"] and days >= policy["minDays"])
    if not rows:
        return dict(summary, score=0)
    if rows[0]["kind"] == "scan":
        seen = sum(r["seen"] for r in rows)
        eligible = sum(r["eligible"] for r in rows)
        return dict(summary, seen=seen, eligible=eligible, score=round(eligible / max(1, seen), 4))
    results = [r[48] for r in rows]
    values = []
    for m in results:
        leading = 1 if positive(m) else 0.25 if any(m.get(k) for k in ("responses", "shares", "saves")) else 0
        value = (
            weights[brand.CONVERSION_WEIGHT]
            if m.get("conversions")
            else weights["activation"]
            if m.get("activations")
            else weights["leading"] * leading
        )
        values.append(-weights["leading"] if m["negative"] else value)
    recent = policy["minTrials"]
    declining = n >= 2 * recent and any(v > 0 for v in values[:-recent]) and max(values[-recent:]) <= 0
    score = sum(values[-recent:]) / recent if declining else sum(values) / n
    return dict(
        summary,
        score=round(score, 4),
        declining=declining,
        qualifiedActions=sum(positive(m) for m in results),
        authorActions=sum(bool(m.get("author")) for m in results)
        if all("author" in m for m in results)
        else None,
        negativeActions=sum(m["negative"] > 0 for m in results),
        attributed=sum("conversions" in m for m in results),
        conversions=sum(m.get("conversions", 0) for m in results),
    )


def matches(row, choice):
    return all(row.get(k) == v for k, v in choice.items())


def compare(options, events, mature, cfg, state, platform, totals):
    require(isinstance(options, list) and len(options) >= 2, "Supply at least two choices")
    for option in options:
        check_choice(option, cfg, state, platform, planning=True)
    base = options[0]
    require(
        all(o.keys() == base.keys() and o["kind"] == base["kind"] for o in options),
        "Compare within one action type",
    )
    changes = [k for k in base if len({o[k] for o in options}) > 1]
    require(len(changes) == 1 and changes[0] != "scenario", "Change one factor within one scenario")
    axis = changes[0]
    require(len({o[axis] for o in options}) == len(options), "Duplicate choices")
    if axis == "source":
        require(not any(o["source"] in OWN for o in options), "Keep own and warm replies separate")
    policy = cfg["feedback"]
    cfg_policy = state["policyConfig"]
    ranking = []
    for choice in options:
        stats = summarize([r for r in mature if matches(r, choice)], policy, cfg_policy["rewardWeights"])
        ranking.append(dict(choice=choice, attempts=sum(matches(r, choice) for r in events), **stats))
    basis = "action_outcomes"
    if base["kind"] == "scan":
        basis = "eligible_per_reviewed"
        for r in ranking:
            conversation = dict(r["choice"], kind="reply")
            replies = [e for e in mature if matches(e, conversation)]
            r["replies"] = summarize(replies, policy, cfg_policy["rewardWeights"])
        if all(r["ready"] and r["replies"]["ready"] for r in ranking):
            basis = "reply_outcomes"
            for r in ranking:
                r["yieldRate"] = r["score"]
                r["score"] = r["replies"]["score"]
    ready = [r for r in ranking if r["ready"]]
    if not ready and base["kind"] != "scan":
        # Transfer evidence only within the same need or story scenario.
        fixed = {"kind", axis, "scenario" if base["kind"] == "post" else "target"}
        if axis in {"formula", "motion", *creative.REEL}:
            # Borrow across topics and personas, never across creative treatments.
            fixed.update(base.keys() - {"topic", "persona"})
        if base.get("source") in OWN:
            fixed.add("source")
        for r in ranking:
            context = {k: r["choice"][k] for k in fixed}
            related = [
                e for e in mature if matches(e, context) and ("source" in context or e.get("source") not in OWN)
            ]
            r["pooled"] = summarize(related, policy, cfg_policy["rewardWeights"])
        if sum(r["pooled"]["ready"] for r in ranking) >= 2:
            basis = "pooled"
            for r in ranking:
                r["exact"] = {k: v for k, v in r.items() if k not in ("choice", "pooled", "attempts")}
                r.update(r.pop("pooled"))
            ready = [r for r in ranking if r["ready"]]
    control = max(ready or ranking[:1], key=lambda r: r["score"])
    other = min((r for r in ranking if r is not control), key=lambda r: (r["attempts"], -r["score"]))
    attempts = totals.get(base["kind"], 0)
    ratio = cfg_policy["exploreRatio"]
    explore = int((attempts + 1) * ratio) > int(attempts * ratio)
    if not ready or control["score"] <= 0:

        def priority(r):
            pooled = r.get("pooled", {})
            hint = pooled.get("score", 0) if pooled.get("ready") else 0
            return (r["attempts"], -hint, pooled.get("n", 0))

        pick = min(ranking, key=priority)
        if control["ready"] and pick is control and not other["ready"]:
            pick = other
        mode = "probe"
    elif explore or control.get("declining"):
        pick, mode = other, "explore"
    else:
        pick, mode = control, "exploit"
    if pick is not control:
        other = pick
    return dict(
        vary=axis,
        basis=basis,
        control=control["choice"],
        challenger=other["choice"],
        next=pick["choice"],
        mode=mode,
        evidence=ranking,
    )


def plan(events, cfg, state, platform, options, now, totals):
    policy = cfg["feedback"]
    early_warn_min = get_breaker_config(state)["earlyWarnMinViews"]
    required_pull = {"responses", "shares", "saves"} if platform == "instagram" else {"responses", "shares"}
    pending, mature, warnings, exposed_posts = [], [], [], []
    for row in events:
        if row["kind"] == "scan":
            mature.append(row)
            continue
        ref = dict(kind=row["kind"], at=row["at"], slot=row["slot"], topic=row["topic"])
        if 48 not in row:
            age = (now - dt.datetime.fromisoformat(row["at"])).total_seconds() / 3600
            pending.append(dict(ref, due=48 if age >= 48 else 24 if age >= 24 and 24 not in row else None))
        m = row.get(48, row.get(24))
        if m is None:
            continue
        if m["negative"]:
            warnings.append(dict(ref, action="review_negative_before_repeating"))
        if row["kind"] == "post":
            if m["views"] < policy["minPostViews"]:
                warnings.append(dict(ref, action="check_distribution"))
                continue
            if m["views"] >= early_warn_min:
                exposed_posts.append((row, m))
                has_zero_eng = (
                    brand.ZERO_SIGNAL_FIELDS <= m.keys()
                    and not any(value for key, value in m.items() if key != "views" and key not in creative.COUNTERS)
                )
                has_measured_zero_pull = required_pull <= m.keys() and not any(m.get(k) for k in PULL_FIELDS)
                if has_zero_eng:
                    warnings.append(dict(ref, action="test_new_opener"))
                elif has_measured_zero_pull:
                    warnings.append(dict(ref, action="check_topic_pull"))
        if 48 in row:
            mature.append(row)

    no_pull_streak, last_no_pull = 0, None
    for row, m in sorted(exposed_posts, key=lambda item: (timestamp(item[0]["at"]), item[0]["slot"])):
        if any(m.get(k) for k in PULL_FIELDS):
            no_pull_streak, last_no_pull = 0, None
        elif required_pull <= m.keys():
            no_pull_streak += 1
            last_no_pull = row
        else:
            no_pull_streak, last_no_pull = 0, None
    if no_pull_streak >= 2 and last_no_pull is not None:
        warnings.append(dict(
            kind="post",
            at=last_no_pull["at"],
            slot=last_no_pull["slot"],
            topic=last_no_pull["topic"],
            scenario=last_no_pull["scenario"],
            streak=no_pull_streak,
            action="switch_topic_strategy",
        ))

    report = dict(
        counts={k: sum(r["kind"] == k for r in mature) for k in KINDS},
        cold=cold_budget(events, policy, now, state.get("patrolPauseUntil")) if platform == "threads" else None,
        pending=pending,
        warnings=warnings,
    )
    groups = defaultdict(list)
    for row in mature:
        if row["kind"] == "reply" and row["source"] not in OWN:
            groups[row["topic"], row["persona"]].append(row)
    report["topicSignals"] = sorted(
        [
            dict(topic=t, persona=p, **summarize(rows, policy, state["policyConfig"]["rewardWeights"]))
            for (t, p), rows in groups.items()
        ],
        key=lambda x: (x["ready"], x["score"]),
        reverse=True,
    )
    report["topicSignals"] = report["topicSignals"][:5]
    posts = [r for r in mature if r["kind"] == "post"]
    weights = state["policyConfig"]["rewardWeights"]
    report["calibration"] = creative.calibration(posts, lambda r: summarize([r], policy, weights)["score"])
    if platform == "instagram":
        report["reelDiagnostics"] = creative.diagnostics(posts, policy)
    report["discoveries"] = discovered_posts(posts, policy, weights)
    if options is not None:
        report["test"] = compare(options, events, mature, cfg, state, platform, totals)
    return report


def discovered_posts(posts, policy, weights):
    groups = defaultdict(list)
    for row in posts:
        if creative.discovery(row.get("formula", "")):
            groups[row["scenario"], row["format"], row["hook"], row["formula"]].append(row)
    candidates = []
    for (scenario, fmt, hook, formula), rows in groups.items():
        stats = summarize(rows, policy, weights)
        if (stats["ready"] and not stats["negativeActions"] and not stats["declining"]
                and len({r["day"] for r in rows if positive(r[48])}) >= policy["minDays"]):
            candidates.append(dict(scenario=scenario, format=fmt, hook=hook, formula=formula, **stats))
    return candidates


def profile_store(cfg, profile):
    matches = [p for p in cfg["allowlistedProfiles"] if p.get("key") == profile]
    require(
        re.fullmatch("[a-z][a-z_]{1,39}", profile)
        and len(matches) == 1
        and brand.matches_profile(cfg, matches[0])
        and matches[0].get("id")
        and matches[0].get("autonomy") in ("L1", "L2")
        and not matches[0].get("paused"),
        "Expected one active, allowlisted profile key",
    )
    platform = matches[0]["platform"]
    path = ROOT / "state" / f"feedback-{profile}.sqlite3"
    return platform, path


def breaker_evidence(posts, state, now):
    """One observation per published post, in publication order across profiles."""
    policy = get_breaker_config(state)
    cb = state.get("circuitBreaker", {})
    start = timestamp(cb["trippedAt"]) if cb.get("trippedAt") else None
    reset = timestamp(cb["lastResetAt"]) if cb.get("lastResetAt") else None
    streak, recovery, decisions = 0, None, []
    for key, platform, row in sorted(posts, key=lambda p: (timestamp(p[2]["at"]), p[0], p[2]["slot"])):
        at = timestamp(row["at"])
        if reset and at <= reset:
            continue
        hours = next((h for h in (48, 24) if h in row and at + dt.timedelta(hours=h) <= now), None)
        m = row.get(hours, {})
        if platform == "threads" and row["format"] == "plain_text":
            if (start and at >= start and hours and not m.get("negative")
                    and any(m.get(k) for k in ("responses", "saves", "dms"))):
                recovery = row["at"]
            continue
        if platform != "instagram" and not (platform == "threads" and row["format"] == "carousel"):
            continue
        # Never treat an unavailable field as zero or include our own follow-ups.
        required = {"views", "responses", "likes", "shares"}
        if platform == "instagram":
            required |= {"saves", "dms"}
        if at + dt.timedelta(hours=24) > now:
            outcome = "not_due"
        elif not hours or type(m.get("views")) is not int:
            outcome = "pending"
        elif m["views"] < policy["earlyWarnMinViews"]:
            outcome = "check_distribution"
        elif any(m.get(k) for k in MEASURES | OPTIONAL):
            outcome = "engagement"
        elif any(type(m.get(k)) is not int or m[k] < 0 for k in required):
            outcome = "pending"
        else:
            outcome = "zero"
        if outcome != "not_due":
            streak = streak + 1 if outcome == "zero" else 0
        decisions.append(dict(profile=key, at=row["at"], slot=row["slot"], hours=hours,
                              views=m.get("views"), outcome=outcome))
    return dict(consecutiveZeroEngagement=streak, minViews=policy["earlyWarnMinViews"],
                recoveryProbeAt=recovery, recent=decisions[-max(6, policy["consecutiveZeroEngagementPosts"]):])


def review_breaker(keys, days=None, apply=False):
    import policy_engine as storage
    from content_core import run_breaker
    cfg, state = config(), load_state()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    cutoff = now - dt.timedelta(days=cfg["feedback"]["postWindowDays"])
    require(len(set(keys)) == len(keys), "Duplicate profile")
    require(days is None or days >= 0, "Negative growth streak")
    active = {p["key"] for p in cfg["allowlistedProfiles"] if not p.get("paused")
              and p.get("autonomy") in ("L1", "L2") and p.get("id") and brand.matches_profile(cfg, p)}
    require(set(keys) == active, "Brand-wide review requires all active authorized profiles")
    posts = []
    for key in keys:
        platform, path = profile_store(cfg, key)
        events, _ = load_events(path, now, cutoff)
        posts.extend((key, platform, row) for row in events if row["kind"] == "post")
    review = breaker_evidence(posts, state, now)
    cb = state.get("circuitBreaker", {})
    policy = get_breaker_config(state)
    due = is_breaker_active(state) and now >= timestamp(cb["resumeHeavyAfter"])
    recover = bool(due and review["recoveryProbeAt"] and days is not None and days < policy["zeroGrowthDays"])
    review.update(status=cb.get("status", "ARMED"), reviewDue=due, growthDays=days, canReset=recover)
    if apply:
        require(days is not None or not is_breaker_active(state), "Verify growth before reviewing an active pause")
        reason = "Verified plain-text recovery at " + review["recoveryProbeAt"] if recover else None
        with redirect_stdout(sys.stderr):
            rc = run_breaker(storage, review["consecutiveZeroEngagement"], days, recover, reason,
                             storage.DEFAULT_STATE_PATH, storage.DEFAULT_HISTORY_PATH, now, evidence=review)
        require(rc == 0, "Breaker update refused")
        review["status"] = load_state()["circuitBreaker"]["status"]
    return review


def read_plan(cfg, state, profile, options=None):
    platform, path = profile_store(cfg, profile)
    now = dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(days=cfg["feedback"]["windowDays"])
    post_cutoff = now - dt.timedelta(days=cfg["feedback"]["postWindowDays"])
    events, totals = load_events(path, cutoff, post_cutoff)
    report = plan(events, cfg, state, platform, options, now, totals)
    if platform == "instagram":
        report["recentMotion"] = opuscar.recent(ROOT, profile, events)
    return report


def config():
    return json.loads((ROOT / "config.json").read_text())


def write_batch(profile, batch, correct=False, project=None):
    cfg = config()
    platform, path = profile_store(cfg, profile)
    require(isinstance(batch, list) and batch, "Supply a nonempty JSON array")
    check_zero_pii(json.dumps(batch), "feedback")
    reel = None
    if project is not None:
        require(platform == "instagram" and len(batch) == 1 and isinstance(batch[0], dict),
                "Supply one confirmed Instagram post for this project")
        reel = opuscar.publication(ROOT, profile, project, batch[0])
    with closing(sqlite3.connect(path)) as db:
        return record(db, batch, cfg, load_state(), platform, correct, dt.datetime.now(dt.timezone.utc), reel)


def route_post(c, result, recent, profile, scenario):
    from content_core import classify_hook_family
    cfg = config()
    platform, _ = profile_store(cfg, profile)
    require(c.account == "official" and not c.paid_ad and
                     (platform, c.platform) in {("threads","threads"), ("instagram","ig_reel")},
                     "Only the matching official organic profile is allowed")
    require(c.format in cfg["feedback"]["formats"][platform], "Unsupported organic format")
    state = load_state()
    require(not is_breaker_active(state) or (c.format == "plain_text" and
                     len(c.root) < 200 and not c.reply1 and not c.reply2), "Breaker requires a short text probe")
    families = [classify_hook_family(line) for line in (recent or [])[-cfg["scoring"]["openerStemCooldownWindow"]:]]
    family = result.hook_family
    if scenario not in cfg["scoring"]["scenarioHookFamilies"]:
        raise FeedbackError("Unknown scenario")
    if family not in cfg["scoring"]["scenarioHookFamilies"].get(scenario, []):
        result.hard_failures.append("SCENARIO_HOOK_MISMATCH")
    if any(w.startswith("REPEATED_OPENER_STEM") for w in result.warnings):
        result.hard_failures.append("REPEATED_OPENER_STEM")
    limit = cfg["scoring"]["hookFamilyMaxConsecutive"]
    if ((limit > 0 and families[-limit:] == [family] * limit) or
            (family == "imperative_stop" and families.count(family) >= cfg["scoring"]["imperativeStopMaxInWindow"])):
        result.hard_failures.append("REPEATED_HOOK_FAMILY")
    result.passed_hard_gates = not result.hard_failures


def rank_posts(survivors, cfg, context, scenario, fmt):
    """Select among gate-passing families, preserving the creative score order within each."""
    profile, topic, persona, presentation = context
    options = [dict(kind="post", topic=topic, persona=persona, scenario=scenario,
                    format=fmt, presentation=presentation, hook=family)
               for family in dict.fromkeys(r.hook_family for _, r in survivors)]
    state = load_state()
    if len(options) == 1:
        platform, _ = profile_store(cfg, profile)
        check_choice(options[0], cfg, state, platform, planning=True)
        return None
    test = read_plan(cfg, state, profile, options)["test"]
    survivors.sort(key=lambda pair: pair[1].hook_family != test["next"]["hook"])
    return test


def pick(profile, context, tournament, judged, fixed_hook, designs, alternate=None, styles=None, avoid=None,
         speaker=None, date=None):
    """Rerank gate-passing candidates with observed score reliability, then apply family evidence."""
    cfg, state = config(), load_state()
    platform, _ = profile_store(cfg, profile)
    topic, persona, scenario, fmt, presentation = context
    require(bool(speaker) == bool(date), "Use --presenter and --date together")
    if speaker:
        require(platform == "instagram" and fmt == "voiced_reel", "Presenter requires an IG voiced_reel")
    report = read_plan(cfg, state, profile)
    weights = report["calibration"].get(fmt, {})
    require(not tournament.get("diversityWarnings"), "Repair the tournament first")
    pool = tournament["survivors"]
    scores = creative.score_pool(pool, weights, judged)
    require(isinstance(designs, list) and len(designs) == len(pool), "Tag each survivor in original order")
    expected = {"formula", *creative.REEL} if platform == "instagram" else {"formula"}
    choices = {}
    for item in scores:
        raw = pool[item["index"]]
        require(raw["account"] == "official" and raw["platform"] ==
                {"threads": "threads", "instagram": "ig_reel"}[platform], "Wrong account or platform")
        hook = item["hook"]
        choice = dict(kind="post", topic=topic, persona=persona, scenario=scenario,
                      format=fmt, presentation=presentation, hook=hook)
        design = designs[item["index"]]
        require(isinstance(design, dict) and design.keys() == expected, "Expected formula and applicable Reel tags")
        check_choice(dict(choice, **design), cfg, state, platform, planning=True)
        choices[hook] = choice
    if tournament.get("feedback") is not None:
        original = tournament["feedback"]["next"]
        require(original == choices.get(original["hook"]), "Tournament context mismatch")
    test = None
    if fixed_hook is not None:
        require(fixed_hook in choices, "Missing passing control family")
        family = fixed_hook
    elif len(choices) > 1:
        test = read_plan(cfg, state, profile, list(choices.values()))["test"]
        family = test["next"]["hook"]
    else:
        family = next(iter(choices))
    shortlist = [item for item in scores if item["hook"] == family]
    variants, sources = [], []
    for item in shortlist:
        option = dict(choices[family], **designs[item["index"]])
        if option not in variants:
            variants.append(option)
            sources.append(item)
    # Keep the approved caption, its raw forecast and the other three Reel elements identical.
    if alternate is not None:
        require(fixed_hook and platform == "instagram" and len(shortlist) == 1 and
                isinstance(alternate, dict) and len(alternate) == 1 and alternate.keys() <= creative.REEL.keys(),
                "Use one alternate Reel element with one passing fixed-family caption")
        variants.append(dict(variants[0], **alternate))
        sources.append(sources[0])
    design_test = None
    selected = variants[0]
    if len(variants) > 1:
        require(fixed_hook is not None, "Fix the family with --hook before testing creative variants")
        design_test = read_plan(cfg, state, profile, variants)["test"]
        selected = design_test["next"]
    winner = sources[variants.index(selected)]
    action = dict(selected, prediction=winner["prediction"])
    result = dict(index=winner["index"], action=action, ranking=scores,
                  calibration=weights, test=test, designTest=design_test)
    if platform == "instagram" and fmt == "voiced_reel":
        names = opuscar.shortlist(selected, report["recentMotion"], styles, avoid)
        motion_test = None
        slug = names[0]
        if len(names) > 1:
            options = [dict(selected, motion=name) for name in names]
            motion_test = read_plan(cfg, state, profile, options)["test"]
            slug = motion_test["next"]["motion"]
        if speaker:
            result["presenter"] = presenter.choose(ROOT, cfg, state, profile, speaker, date)
        action["motion"] = slug
        result["opuscar"] = dict(**opuscar.describe(slug), recent=report["recentMotion"],
                                 alternatives=[s for s in names if s != slug], test=motion_test)
    else:
        require(styles is None and avoid is None, "Use voiced_reel to select Opuscar motion")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    record_cmd = sub.add_parser("record", help="Read actions or snapshots as a JSON array on stdin")
    record_cmd.add_argument("--project", help="Bind one confirmed Reel to its verified Opuscar project")
    record_cmd.add_argument("--correct", action="store_true", help="Replace a verified erroneous row")
    breaker = sub.add_parser("breaker", help="Review verified post evidence across the active brand")
    breaker.add_argument("profiles", nargs="+")
    breaker.add_argument("--zero-growth-days", type=int, help="Verified consecutive complete days only")
    breaker.add_argument("--apply", action="store_true", help="Update state after reconciling all sources")
    plan_cmd = sub.add_parser("plan", help="Report pending actions, cold budget and topic signals")
    plan_cmd.add_argument("--rank", action="store_true", help="Compare alternatives from a JSON array on stdin")
    catalog = sub.add_parser("formulas", help="Show applicable Traditional Chinese writing patterns")
    catalog.add_argument("--scenario", required=True)
    audit = sub.add_parser("audit", help="Compare anonymous reference cohorts from stdin, read only")
    selection = sub.add_parser("pick", help="Read a passing tournament JSON on stdin and freeze raw scores")
    selection.add_argument("--context", nargs=5, required=True, metavar=("TOPIC", "PERSONA", "SCENARIO", "FORMAT", "PRESENTATION"))
    selection.add_argument("--judged", action="store_true", help="Only with a completed blind judge round")
    selection.add_argument("--designs", type=json.loads, required=True, help="JSON tag objects in survivor order")
    selection.add_argument("--presenter", help="Optional local presenter from opuscar.py catalog")
    selection.add_argument("--date", help="Local publication date for the presenter, YYYY-MM-DD")
    selection.add_argument("--styles", nargs="+", help="Restrict motion to these suitable Opuscar slugs")
    selection.add_argument("--avoid", nargs="+", help="Also exclude motion families near this scheduled slot")
    selection.add_argument("--alternate", type=json.loads, help="One alternate Reel element for the same caption")
    selection.add_argument("--hook", help="Hold this passing family fixed for a different test")
    for command in (record_cmd, plan_cmd, catalog, audit, selection):
        command.add_argument("profile", help="Non-personal key in allowlistedProfiles")
    args = parser.parse_args()
    if args.command == "breaker":
        result = review_breaker(args.profiles, args.zero_growth_days, args.apply)
    elif args.command == "formulas":
        cfg = config()
        profile_store(cfg, args.profile)
        families = cfg["scoring"]["scenarioHookFamilies"][args.scenario]
        local = read_plan(cfg, load_state(), args.profile)["discoveries"]
        result = dict(catalog=creative.guide(families),
                      localCandidates=[r for r in local if r["scenario"] == args.scenario and r["hook"] in families])
    elif args.command == "audit":
        profile_store(config(), args.profile)
        result = creative.audit(json.load(sys.stdin))
    elif args.command == "pick":
        result = pick(args.profile, args.context, json.load(sys.stdin), args.judged, args.hook, args.designs, args.alternate,
                      args.styles, args.avoid, args.presenter, args.date)
    elif args.command == "record":
        result = write_batch(args.profile, json.load(sys.stdin), args.correct, args.project)
    else:
        options = json.load(sys.stdin) if args.rank else None
        if args.rank:
            require(options is not None, "Expected test options")
        result = read_plan(config(), load_state(), args.profile, options)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, sqlite3.Error, AttributeError) as exc:
        message = str(exc) if isinstance(exc, (FeedbackError, creative.CreativeError, opuscar.MotionError, presenter.PresenterError)) else "Check input and configuration"
        sys.exit(f"Feedback error: {message}")
