"""Brand-independent decisions. Callers provide local policy, state and I/O."""
from __future__ import annotations

import datetime as dt
import math
from pathlib import Path
import re
import sys
from typing import Any


OPENER_STEM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("拜託", re.compile(r"^[「『\"'【\[]*\s*拜託")),
    ("WAIT", re.compile(r"^[「『\"'【\[]*\s*wait\b", re.I)),
    ("STOP", re.compile(r"^[「『\"'【\[]*\s*stop\b", re.I)),
    ("DON'T", re.compile(r"^[「『\"'【\[]*\s*don'?t\b", re.I)),
    ("NEVER", re.compile(r"^[「『\"'【\[]*\s*never\b", re.I)),
    ("先別", re.compile(r"^[「『\"'【\[]*\s*先別")),
    ("千萬別", re.compile(r"^[「『\"'【\[]*\s*千萬別")),
    ("別再", re.compile(r"^[「『\"'【\[]*\s*別再")),
    ("不要再", re.compile(r"^[「『\"'【\[]*\s*不要再")),
    ("HARD_TRUTH", re.compile(r"^[「『\"'【\[]*\s*(?:hard\s+truth|unpopular\s+opinion|實話|老實[講說])", re.I)),
    ("WHY", re.compile(r"^[「『\"'【\[]*\s*(?:why\b|為什麼)", re.I)),
    ("STILL", re.compile(r"^[「『\"'【\[]*\s*(?:still\b|(?:你)?還在)", re.I)),
)

HOOK_FAMILY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("news_shock", re.compile(r"居然|竟然|突襲|凌晨|剛(?:剛|實測|公開|上線)|正式(?:開放|上線)|免候補|just\s+(?:dropped|launched|released|published|shipped|opened)|actually\s+published|\bovernight\b", re.I)),
    ("proof_number", re.compile(r"實測|拆解|真實帳單|公開|從\s*\d+|(?:we\s+|i\s+)?(?:tested|audited)\s+\d+|real\s+numbers|breakdown|\d+x\s+(?:more|higher|shares|views)", re.I)),
    ("pain_question", re.compile(r"(?:^(?:are\s+you\s+)?still\b|(?:你)?還在|每天花|是不是還在|still\s+\w+ing).{0,100}[？?]", re.I)),
    ("contrarian_truth", re.compile(r"實話|老實[講說]|真相|不是.{1,16}[，,、]|打臉|九成|十次有九次|為什麼|hard\s+truth|unpopular|myth|wrong\s+way|^why\b|9\s+out\s+of\s+10|most\s+(?:people|creators|teams)\s+(?:get|think|waste)", re.I)),
    ("pain_question", re.compile(r"[？?]\s*$")),
    ("imperative_stop", re.compile(r"^(?:[「『\"'【\[]*\s*)?(?:拜託|先別|千萬別|別再|不要再|停止|wait\b|stop\b|don'?t\b|never\b)", re.I)),
)

def extract_opener_stem(first_line: str) -> str | None:
    """Return normalized leading opener stem if Line 1 uses a recurring formulaic prefix."""
    s = (first_line or "").strip()
    if not s:
        return None
    for stem, pat in OPENER_STEM_PATTERNS:
        if pat.search(s):
            return stem
    prefix = re.match(r"[a-zA-Z]+|[一-鿿]{1,3}", s)
    return (prefix[0] if prefix else s[:4]).casefold()


def classify_hook_family(first_line: str) -> str:
    """Classify Line 1 into one of 5 context-matched hook families (or 'other')."""
    s = (first_line or "").strip()
    if not s:
        return "other"
    stem = extract_opener_stem(s)
    if stem in ("拜託", "WAIT", "STOP", "DON'T", "NEVER", "先別", "千萬別", "別再", "不要再"):
        return "imperative_stop"
    for family, pat in HOOK_FAMILY_PATTERNS:
        if pat.search(s):
            return family
    return "other"


def is_in_cooldown(arm: dict[str, Any], as_of: dt.date) -> bool:
    cooldown = arm.get("cooldownUntil")
    if not cooldown:
        return False
    try:
        return dt.date.fromisoformat(cooldown) > as_of
    except ValueError:
        return False


def score_arm(
    arm: dict[str, Any],
    total_dim_trials: int,
    ucb_weight: float,
    as_of: dt.date,
) -> dict[str, Any]:
    """Compute Exploit (posterior mean) & Explore (UCB) scores for one arm."""
    trials = max(0, int(arm.get("trials", 0)))
    wins = max(0, int(arm.get("wins", 0)))
    iterates = max(0, int(arm.get("iterates", 0)))
    kills = max(0, int(arm.get("kills", 0)))
    reward_sum = float(arm.get("rewardSum", 0.0))

    # Beta(1, 1) uniform prior on effective win rate; iterates count as 0.4 partial credit.
    alpha = 1.0 + wins + 0.4 * iterates
    beta = 1.0 + kills + 0.6 * iterates
    win_rate_mean = alpha / (alpha + beta)

    # Reward-per-trial signal (normalized gently into [0, 1] via 1 - exp(-x/6)).
    avg_reward = reward_sum / trials if trials > 0 else 0.0
    reward_signal = 1.0 - math.exp(-avg_reward / 6.0) if avg_reward > 0 else 0.0

    exploit_score = 0.55 * win_rate_mean + 0.45 * reward_signal

    # UCB exploration bonus: highest when trials == 0, shrinks as evidence accumulates.
    effective_total = max(2, total_dim_trials + 1)
    explore_bonus = ucb_weight * math.sqrt(math.log(effective_total) / (trials + 1.0))

    in_cooldown = is_in_cooldown(arm, as_of)
    fatigued = arm.get("status") == "FATIGUED"
    if in_cooldown:
        exploit_score *= 0.1
        explore_bonus *= 0.1
    elif fatigued:
        exploit_score *= 0.85

    return {
        "exploit": round(exploit_score, 3),
        "explore": round(exploit_score + explore_bonus, 3),
        "winRateMean": round(win_rate_mean, 3),
        "trials": trials,
        "status": arm.get("status", "EXPLORE"),
        "inCooldown": in_cooldown,
    }


def get_breaker_config(state: dict[str, Any]) -> dict[str, int]:
    raw = state.get("policyConfig", {}).get("circuitBreaker", {})
    return {
        "consecutiveZeroEngagementPosts": int(raw.get("consecutiveZeroEngagementPosts", 3)),
        "zeroGrowthDays": int(raw.get("zeroGrowthDays", 5)),
        "pauseHeavyProductionHours": int(raw.get("pauseHeavyProductionHours", 48)),
        "earlyWarnMinViews": int(raw.get("earlyWarnMinViews", 80)),
    }


def is_breaker_active(state: dict[str, Any]) -> bool:
    return state.get("circuitBreaker", {}).get("status") == "TRIPPED"


def run_breaker(
    storage,
    zero_engagement_streak: int | None,
    zero_growth_days: int | None,
    reset: bool,
    reason: str | None,
    state_path: Path,
    history_path: Path,
    now: dt.datetime | None = None,
    *, evidence: dict | None = None,
) -> int:
    ref = now or dt.datetime.now(dt.timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=dt.timezone.utc)
    if reason:
        storage.check_zero_pii(reason, "circuit breaker reason")

    state = storage.load_state(state_path)
    cfg = get_breaker_config(state)
    cb = state.setdefault(
        "circuitBreaker",
        {
            "status": "ARMED",
            "trippedAt": None,
            "resumeHeavyAfter": None,
            "reason": None,
            "consecutiveZeroEngagement": 0,
            "consecutiveZeroGrowthDays": 0,
        },
    )

    if not reset and zero_engagement_streak is None and zero_growth_days is None:
        print(f"CIRCUIT BREAKER {cb['status']} (resumeHeavyAfter={cb.get('resumeHeavyAfter')})")
        return 0

    if evidence is None and zero_engagement_streak is not None and zero_engagement_streak > 0:
        print("Use feedback.py breaker with verified post snapshots instead of a raw streak.", file=sys.stderr)
        return 1

    if reset:
        if not is_breaker_active(state):
            return 0
        if not reason or ref < dt.datetime.fromisoformat(cb["resumeHeavyAfter"]):
            print("Wait for the full pause and supply --reason with confirmed probe recovery.", file=sys.stderr)
            return 1
        cb["status"] = "ARMED"
        cb["lastResetAt"] = ref.isoformat(timespec="seconds")
        cb["trippedAt"] = None
        cb["resumeHeavyAfter"] = None
        cb["reason"] = reason or "Reset after lightweight probe earned real engagement"
        cb["consecutiveZeroEngagement"] = 0
        cb["consecutiveZeroGrowthDays"] = (zero_growth_days if zero_growth_days is not None
                                           else cb.get("consecutiveZeroGrowthDays", 0))
        state["updatedAt"] = storage.today_iso(ref.date())
        storage.save_state(state, state_path)
        storage.append_history(
            {
                "timestamp": ref.isoformat(),
                "action": "circuit_breaker_reset",
                "reason": cb["reason"],
            },
            history_path=history_path,
        )
        print(f"CIRCUIT BREAKER ARMED: {cb['reason']}")
        return 0

    ze = int(zero_engagement_streak) if zero_engagement_streak is not None else int(cb.get("consecutiveZeroEngagement", 0))
    zg = int(zero_growth_days) if zero_growth_days is not None else int(cb.get("consecutiveZeroGrowthDays", 0))
    cb["consecutiveZeroEngagement"] = max(0, ze)
    cb["consecutiveZeroGrowthDays"] = max(0, zg)

    triggers: list[str] = []
    if evidence is not None and ze >= cfg["consecutiveZeroEngagementPosts"]:
        triggers.append(f"{ze} consecutive zero-engagement posts (limit={cfg['consecutiveZeroEngagementPosts']})")
    if zero_growth_days is not None and zg >= cfg["zeroGrowthDays"]:
        triggers.append(f"{zg} consecutive zero-growth days (limit={cfg['zeroGrowthDays']})")

    if triggers and not is_breaker_active(state):
        pause_hrs = cfg["pauseHeavyProductionHours"]
        resume_after = (ref + dt.timedelta(hours=pause_hrs)).isoformat(timespec="seconds")
        trip_reason = reason or "; ".join(triggers)
        cb["status"] = "TRIPPED"
        cb["trippedAt"] = ref.isoformat(timespec="seconds")
        cb["resumeHeavyAfter"] = resume_after
        cb["reason"] = trip_reason
        state["updatedAt"] = storage.today_iso(ref.date())
        storage.save_state(state, state_path)
        storage.append_history(
            {
                "timestamp": ref.isoformat(),
                "action": "circuit_breaker_tripped",
                "observations": evidence["recent"] if evidence else [],
                "consecutiveZeroEngagement": ze,
                "consecutiveZeroGrowthDays": zg,
                "resumeHeavyAfter": resume_after,
                "reason": trip_reason,
            },
            history_path=history_path,
        )
        print(
            f"[CIRCUIT BREAKER TRIPPED] {trip_reason}. "
            f"Pause heavy carousels/videos until {resume_after}; switch to lightweight rapid A/B probes."
        )
        return 0

    state["updatedAt"] = storage.today_iso(ref.date())
    storage.save_state(state, state_path)
    print(
        f"CIRCUIT BREAKER {cb['status']} "
        f"(zero_engagement_streak={ze}/{cfg['consecutiveZeroEngagementPosts']}, "
        f"zero_growth_days={zg}/{cfg['zeroGrowthDays']})"
    )
    return 0


def update_arm(arm, previous, effective_verdict, reward, activations, conversions,
               fatigue_limit, cooldown_until):
    """Apply one graded observation after the replay guard."""
    if previous == "INCONCLUSIVE":
        arm["starved"] = max(0, int(arm.get("starved", 0)) - 1)
    if effective_verdict == "INCONCLUSIVE":
        arm["starved"] = int(arm.get("starved", 0)) + 1
        return

    arm["trials"] = int(arm.get("trials", 0)) + 1
    arm["rewardSum"] = round(float(arm.get("rewardSum", 0.0)) + reward, 3)

    if effective_verdict == "WON":
        arm["wins"] = int(arm.get("wins", 0)) + 1
        arm["consecutiveDeclines"] = 0
        arm["cooldownUntil"] = None
        if arm["wins"] >= 2 or conversions >= 1:
            arm["status"] = "PROVEN"
    elif effective_verdict == "ITERATE":
        arm["iterates"] = int(arm.get("iterates", 0)) + 1
        has_downstream = activations > 0 or conversions > 0
        if has_downstream:
            arm["consecutiveDeclines"] = 0
        else:
            arm["consecutiveDeclines"] = int(arm.get("consecutiveDeclines", 0)) + 1
            if arm["consecutiveDeclines"] >= max(3, fatigue_limit + 1) and arm.get("status") == "PROVEN":
                arm["status"] = "FATIGUED"
    elif effective_verdict == "KILLED":
        arm["kills"] = int(arm.get("kills", 0)) + 1
        arm["consecutiveDeclines"] = int(arm.get("consecutiveDeclines", 0)) + 1
        if arm["kills"] > int(arm.get("wins", 0)):
            arm["status"] = "GRAVEYARD"
            arm["cooldownUntil"] = cooldown_until
        elif arm["consecutiveDeclines"] >= fatigue_limit:
            arm["status"] = "FATIGUED"


def classify_verdict(metrics, age_hours: float) -> str:
    likes = metrics.likes or 0
    views = metrics.views or 0
    if metrics.authorReplied is True or (metrics.replies or 0) >= 1 or likes >= 3 or views >= 150:
        return "HIT"
    if likes >= 1 or views >= 50:
        return "ITERATE"
    if all(value is None for value in (metrics.likes, metrics.views, metrics.replies, metrics.authorReplied)):
        return "PENDING"
    return "FLOP" if age_hours >= 48 else "PENDING"


def feedback_key(records, record, parse_timestamp):
    sent = parse_timestamp(record.sentAt).replace(microsecond=0)
    slot = sum(r.account == "official" and parse_timestamp(r.sentAt).replace(microsecond=0) == sent
               for r in records[:records.index(record)])
    return dict(kind="reply", at=sent.isoformat(), slot=slot)
