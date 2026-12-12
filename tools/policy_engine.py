#!/usr/bin/env python3
"""Self-Improving Content & Distribution Policy Engine (Beta-UCB Bandit + Small-N Guard).

Commands:
    python3 tools/policy_engine.py validate
    python3 tools/policy_engine.py status
    python3 tools/policy_engine.py breaker --zero-engagement-streak N --zero-growth-days M [--reason "..."]
    python3 tools/policy_engine.py breaker --reset [--reason "..."]
    python3 tools/policy_engine.py grade <exp_id> --verdict <WON|ITERATE|KILLED|INCONCLUSIVE> \\
        --learning "<concise takeaway>" [--impressions N] [--clicks N] [--activations N] \\
        [--conversions N] [--zero-engagement] [--force]

Design goals:
  1. Zero PII: refuses to write emails or customer IDs into state files.
  2. Small-N Starved Guard + Zero-Engagement Override: prevents killing genuinely
     under-exposed tests, while allowing early kills once impressions >= earlyWarnMinViews
     with literally zero engagement (--zero-engagement).
  3. Circuit Breaker: automatically pauses heavy production (carousels/videos) for 48h
     after consecutive zero-engagement flops or zero-growth days, switching into fast
     lightweight A/B probes until real signal returns.
  4. Explore / Exploit (70/30): ranks arms across all configured dimensions using
     Beta(1,1) posterior mean (Exploit) + UCB bonus (Explore), honoring fatigue & cooldowns.
  5. Automatic Graveyard Sync: appends killed experiments to GRAVEYARD.md with cooldown dates.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_PATH = REPO_ROOT / "state" / "arms.json"
DEFAULT_HISTORY_PATH = REPO_ROOT / "state" / "policy_history.jsonl"
DEFAULT_GRAVEYARD_PATH = REPO_ROOT / "GRAVEYARD.md"

PII_PATTERNS = [
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"\bcus_[A-Za-z0-9]{8,}\b"),
    re.compile(r"\bsub_[A-Za-z0-9]{8,}\b"),
]
VALID_VERDICTS = ("WON", "ITERATE", "KILLED", "INCONCLUSIVE")


def today_iso(now: dt.date | None = None) -> str:
    return (now or dt.date.today()).isoformat()


def check_zero_pii(text: str, label: str) -> None:
    for pat in PII_PATTERNS:
        if pat.search(text):
            raise ValueError(f"Zero-PII violation detected in {label}; refusing write.")


def load_state(state_path: Path = DEFAULT_STATE_PATH) -> dict[str, Any]:
    with state_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state: dict[str, Any], state_path: Path = DEFAULT_STATE_PATH) -> None:
    serialized = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    check_zero_pii(serialized, str(state_path))
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(serialized, encoding="utf-8")


def append_history(entry: dict[str, Any], history_path: Path = DEFAULT_HISTORY_PATH) -> None:
    line = json.dumps(entry, ensure_ascii=False)
    check_zero_pii(line, str(history_path))
    history_path.parent.mkdir(parents=True, exist_ok=True)
    with history_path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def is_in_cooldown(arm: dict[str, Any], as_of: dt.date) -> bool:
    cooldown = arm.get("cooldownUntil")
    if not cooldown:
        return False
    try:
        return dt.date.fromisoformat(cooldown) > as_of
    except ValueError:
        return False


def score_arm(arm: dict[str, Any], total_dim_trials: int, ucb_weight: float, as_of: dt.date) -> dict[str, Any]:
    """Compute Exploit (Beta posterior + reward) and Explore (UCB) scores."""
    trials = max(0, int(arm.get("trials", 0)))
    wins = max(0, int(arm.get("wins", 0)))
    iterates = max(0, int(arm.get("iterates", 0)))
    kills = max(0, int(arm.get("kills", 0)))
    reward_sum = float(arm.get("rewardSum", 0.0))

    alpha = 1.0 + wins + 0.4 * iterates
    beta = 1.0 + kills + 0.6 * iterates
    win_rate_mean = alpha / (alpha + beta)

    avg_reward = reward_sum / trials if trials > 0 else 0.0
    reward_signal = 1.0 - math.exp(-avg_reward / 6.0) if avg_reward > 0 else 0.0
    exploit_score = 0.55 * win_rate_mean + 0.45 * reward_signal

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


def cmd_validate(state_path: Path) -> int:
    state = load_state(state_path)
    check_zero_pii(state_path.read_text(encoding="utf-8"), str(state_path))

    errors: list[str] = []
    arms = state.get("arms", {})
    if not isinstance(arms, dict) or not arms:
        errors.append("state/arms.json missing non-empty 'arms' object")

    experiments = state.get("experiments", {})
    for exp_id, exp in experiments.items():
        spec = REPO_ROOT / exp.get("specFile", "")
        if not spec.is_file():
            errors.append(f"{exp_id}: specFile not found: {exp.get('specFile')}")
        for dim, arm_keys in exp.get("arms", {}).items():
            if dim not in arms:
                errors.append(f"{exp_id}: unknown arm dimension '{dim}'")
                continue
            for arm_key in arm_keys:
                if arm_key not in arms[dim]:
                    errors.append(f"{exp_id}: unknown arm '{arm_key}' in dimension '{dim}'")

    registered_specs = {exp.get("specFile") for exp in experiments.values()}
    for path_str in sorted(glob.glob(str(REPO_ROOT / "experiments" / "exp-*.md"))):
        rel = os.path.relpath(path_str, REPO_ROOT)
        if rel not in registered_specs:
            errors.append(f"Unregistered experiment spec file: {rel}")

    if errors:
        print("VALIDATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    total_arms = sum(len(v) for v in arms.values() if isinstance(v, dict))
    print(f"VALIDATION PASS: {len(experiments)} experiments, {total_arms} arms across {len(arms)} dimensions, zero PII.")
    return 0


def get_breaker_config(state: dict[str, Any]) -> dict[str, int]:
    raw = state.get("policyConfig", {}).get("circuitBreaker", {})
    return {
        "consecutiveZeroEngagementPosts": int(raw.get("consecutiveZeroEngagementPosts", 3)),
        "zeroGrowthDays": int(raw.get("zeroGrowthDays", 5)),
        "pauseHeavyProductionHours": int(raw.get("pauseHeavyProductionHours", 48)),
        "earlyWarnMinViews": int(raw.get("earlyWarnMinViews", 80)),
    }


def is_breaker_active(state: dict[str, Any], now: dt.datetime | None = None) -> bool:
    cb = state.get("circuitBreaker")
    if not isinstance(cb, dict) or cb.get("status") != "TRIPPED":
        return False
    resume = cb.get("resumeHeavyAfter")
    if not resume:
        return True
    try:
        ref = now or dt.datetime.now(dt.timezone.utc)
        resume_dt = dt.datetime.fromisoformat(resume)
        if resume_dt.tzinfo is None:
            resume_dt = resume_dt.replace(tzinfo=dt.timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=dt.timezone.utc)
        return resume_dt > ref
    except ValueError:
        return True


def cmd_breaker(
    zero_engagement_streak: int | None,
    zero_growth_days: int | None,
    reset: bool,
    reason: str | None,
    state_path: Path,
    history_path: Path,
    now: dt.datetime | None = None,
) -> int:
    ref = now or dt.datetime.now(dt.timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=dt.timezone.utc)
    if reason:
        check_zero_pii(reason, "circuit breaker reason")

    state = load_state(state_path)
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

    if reset:
        cb["status"] = "ARMED"
        cb["trippedAt"] = None
        cb["resumeHeavyAfter"] = None
        cb["reason"] = reason or "Reset after lightweight probe earned real engagement"
        cb["consecutiveZeroEngagement"] = 0
        cb["consecutiveZeroGrowthDays"] = 0
        state["updatedAt"] = today_iso(ref.date())
        save_state(state, state_path)
        append_history(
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
    if ze >= cfg["consecutiveZeroEngagementPosts"]:
        triggers.append(f"{ze} consecutive zero-engagement posts (limit={cfg['consecutiveZeroEngagementPosts']})")
    if zg >= cfg["zeroGrowthDays"]:
        triggers.append(f"{zg} consecutive zero-growth days (limit={cfg['zeroGrowthDays']})")

    if triggers:
        pause_hrs = cfg["pauseHeavyProductionHours"]
        resume_after = (ref + dt.timedelta(hours=pause_hrs)).isoformat(timespec="seconds")
        trip_reason = reason or "; ".join(triggers)
        cb["status"] = "TRIPPED"
        cb["trippedAt"] = ref.isoformat(timespec="seconds")
        cb["resumeHeavyAfter"] = resume_after
        cb["reason"] = trip_reason
        state["updatedAt"] = today_iso(ref.date())
        save_state(state, state_path)
        append_history(
            {
                "timestamp": ref.isoformat(),
                "action": "circuit_breaker_tripped",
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

    if cb.get("status") == "TRIPPED" and not is_breaker_active(state, now=ref):
        cb["status"] = "ARMED"
        cb["trippedAt"] = None
        cb["resumeHeavyAfter"] = None
        cb["reason"] = "Pause window elapsed"

    state["updatedAt"] = today_iso(ref.date())
    save_state(state, state_path)
    print(
        f"CIRCUIT BREAKER {cb['status']} "
        f"(zero_engagement_streak={ze}/{cfg['consecutiveZeroEngagementPosts']}, "
        f"zero_growth_days={zg}/{cfg['zeroGrowthDays']})"
    )
    return 0


def cmd_status(state_path: Path, as_of: dt.date | None = None) -> int:
    as_of_date = as_of or dt.date.today()
    state = load_state(state_path)
    cfg = state["policyConfig"]
    ucb_w = float(cfg.get("ucbExplorationWeight", 1.25))
    ns = state["northStar"]

    print(f"=== Agentic Content OS Policy Status ({as_of_date.isoformat()}) ===")
    cb = state.get("circuitBreaker", {})
    if is_breaker_active(state):
        print(
            f"[CIRCUIT BREAKER TRIPPED] Heavy production PAUSED until {cb.get('resumeHeavyAfter')} "
            f"-- reason: {cb.get('reason')}. Run lightweight rapid A/B probes only until real signal returns!"
        )
    elif isinstance(cb, dict) and cb:
        bcfg = get_breaker_config(state)
        print(
            f"Circuit Breaker: ARMED "
            f"(zero_engagement_streak={cb.get('consecutiveZeroEngagement', 0)}/{bcfg['consecutiveZeroEngagementPosts']}, "
            f"zero_growth_days={cb.get('consecutiveZeroGrowthDays', 0)}/{bcfg['zeroGrowthDays']})"
        )
    print(
        f"North Star ({ns['metric']}): baseline={ns['baseline']} | "
        f"Exploit/Explore: {int(cfg['exploitRatio']*100)}/{int(cfg['exploreRatio']*100)}"
    )

    goal = state.get("goal")
    if isinstance(goal, dict):
        target = int(goal.get("targetNewConversions", 0))
        current = int(goal.get("currentNewConversions", 0))
        remaining = max(0, target - current)
        print(
            f"Goal ({goal.get('windowStart')} -> {goal.get('windowEnd')}): "
            f"{current}/{target} conversions ({remaining} remaining)"
        )

    bn = state.get("funnelBottlenecks", {})
    alloc = bn.get("recommendedEngineAllocation", {})
    if alloc:
        print("\n--- Funnel Engine Allocation ---")
        for engine, pct in sorted(alloc.items(), key=lambda kv: -kv[1]):
            print(f"  {engine:<22} {int(round(pct * 100)):>3}%")
        for flag in bn.get("flags", []):
            print(f"  [BOTTLENECK] {flag}")

    print("\n--- Arm Rankings (Exploit = Posterior Mean | Explore = UCB) ---")
    total_downstream = sum(
        int(exp.get("observed", {}).get("activations", 0)) + int(exp.get("observed", {}).get("conversions", 0))
        for exp in state.get("experiments", {}).values()
    )
    if total_downstream == 0:
        print(
            "  [ATTRIBUTION WARNING] 0 attributed activations/conversions across registered experiments -- "
            "arm rankings reflect leading verdicts only, not revenue attribution yet."
        )
    for dim, dim_arms in state["arms"].items():
        total_trials = sum(int(a.get("trials", 0)) for a in dim_arms.values())
        scored = [(k, a, score_arm(a, total_trials, ucb_w, as_of_date)) for k, a in dim_arms.items()]
        tested = [s for s in scored if s[2]["trials"] > 0 and not s[2]["inCooldown"]]
        exploit_pool = tested if tested else scored
        top_exploit = sorted(exploit_pool, key=lambda x: -x[2]["exploit"])[:2]
        top_explore = sorted([s for s in scored if not s[2]["inCooldown"]], key=lambda x: -x[2]["explore"])[:2]
        print(f"\n[{dim}]")
        print("  Top EXPLOIT: " + ", ".join(f"{k} ({s['exploit']}, {s['status']}, n={s['trials']})" for k, _, s in top_exploit))
        print("  Top EXPLORE: " + ", ".join(f"{k} (ucb={s['explore']}, {s['status']}, n={s['trials']})" for k, _, s in top_explore))

    print("\n--- Experiments ---")
    for exp_id, exp in sorted(state["experiments"].items()):
        obs = exp.get("observed", {})
        print(
            f"  {exp_id} [{exp['status']}/{exp['mode']}] review={exp['reviewDate']} | "
            f"imp={obs.get('impressions', 0)} clicks={obs.get('utmVisitors', 0)} "
            f"act={obs.get('activations', 0)} conv={obs.get('conversions', 0)}"
        )
    return 0


def append_graveyard_row(
    graveyard_path: Path, date_str: str, exp_id: str, arms_summary: str, learning: str, cooldown_until: str
) -> None:
    safe_learning = learning.replace("|", "/").replace("\n", " ").strip()
    check_zero_pii(safe_learning, "graveyard learning")
    row = f"| {date_str} | `{exp_id}` | {arms_summary} | {safe_learning} | `{cooldown_until}` |\n"
    with graveyard_path.open("a", encoding="utf-8") as f:
        f.write(row)


def cmd_grade(
    exp_id: str,
    verdict: str,
    learning: str,
    impressions: int | None,
    clicks: int | None,
    activations: int | None,
    conversions: int | None,
    force: bool,
    state_path: Path,
    graveyard_path: Path,
    history_path: Path,
    as_of: dt.date | None = None,
    zero_engagement: bool = False,
) -> int:
    as_of_date = as_of or dt.date.today()
    date_str = today_iso(as_of_date)
    check_zero_pii(learning, "learning")

    state = load_state(state_path)
    experiments = state.get("experiments", {})
    if exp_id not in experiments:
        print(f"ERROR: Unknown experiment '{exp_id}'.", file=sys.stderr)
        return 1

    exp = experiments[exp_id]
    obs = exp.setdefault("observed", {})
    if impressions is not None:
        obs["impressions"] = impressions
    if clicks is not None:
        obs["utmVisitors"] = clicks
    if activations is not None:
        obs["activations"] = activations
    if conversions is not None:
        obs["conversions"] = conversions

    observed_imp = int(obs.get("impressions", 0))
    starved_min = int(exp.get("starvedMinImpressions", 0))
    early_warn_min = get_breaker_config(state)["earlyWarnMinViews"]
    zero_downstream = (
        int(obs.get("utmVisitors", 0)) == 0
        and int(obs.get("activations", 0)) == 0
        and int(obs.get("conversions", 0)) == 0
    )
    early_zero_eng_kill = zero_engagement and zero_downstream and observed_imp >= early_warn_min

    effective_verdict = verdict
    if verdict == "KILLED" and observed_imp < starved_min and not force and not early_zero_eng_kill:
        print(
            f"SMALL-N GUARD TRIGGERED: {exp_id} has impressions={observed_imp} < "
            f"starvedMinImpressions={starved_min}. Downgrading KILLED -> INCONCLUSIVE "
            "(pass --zero-engagement if >= earlyWarnMinViews with zero total engagement, or --force if structurally broken)."
        )
        effective_verdict = "INCONCLUSIVE"
    elif verdict == "KILLED" and observed_imp < starved_min and early_zero_eng_kill:
        print(
            f"ZERO-ENGAGEMENT EARLY-KILL OVERRIDE: {exp_id} reached {observed_imp} views "
            f"(>= {early_warn_min}) with zero total engagement — bypassing Small-N guard."
        )

    cfg = state["policyConfig"]
    rw = cfg["rewardWeights"]
    cooldown_days = int(cfg.get("cooldownDaysOnKill", 30))
    fatigue_limit = int(cfg.get("fatigueConsecutiveDrops", 2))
    cooldown_until = (as_of_date + dt.timedelta(days=cooldown_days)).isoformat()

    reward = 0.0
    if effective_verdict == "WON":
        reward += rw.get("leading", 1.0) * 1.5
    elif effective_verdict == "ITERATE":
        reward += rw.get("leading", 1.0) * 0.5
    reward += rw.get("activation", 3.0) * int(obs.get("activations", 0))
    reward += rw.get("conversion", 8.0) * int(obs.get("conversions", 0))

    affected_arms: list[str] = []
    for dim, arm_keys in exp.get("arms", {}).items():
        for arm_key in arm_keys:
            arm = state["arms"][dim][arm_key]
            affected_arms.append(f"{dim}:{arm_key}")
            if effective_verdict == "INCONCLUSIVE":
                arm["starved"] = int(arm.get("starved", 0)) + 1
                continue

            arm["trials"] = int(arm.get("trials", 0)) + 1
            arm["rewardSum"] = round(float(arm.get("rewardSum", 0.0)) + reward, 3)

            if effective_verdict == "WON":
                arm["wins"] = int(arm.get("wins", 0)) + 1
                arm["consecutiveDeclines"] = 0
                arm["cooldownUntil"] = None
                if arm["wins"] >= 2 or int(obs.get("conversions", 0)) >= 1:
                    arm["status"] = "PROVEN"
            elif effective_verdict == "ITERATE":
                arm["iterates"] = int(arm.get("iterates", 0)) + 1
                has_downstream = int(obs.get("activations", 0)) > 0 or int(obs.get("conversions", 0)) > 0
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

    exp["status"] = effective_verdict
    exp["verdict"] = effective_verdict
    exp["learning"] = learning
    exp["gradedAt"] = date_str
    state["updatedAt"] = date_str
    save_state(state, state_path)

    if effective_verdict == "KILLED":
        append_graveyard_row(
            graveyard_path=graveyard_path,
            date_str=date_str,
            exp_id=exp_id,
            arms_summary=", ".join(affected_arms[:4]),
            learning=learning,
            cooldown_until=cooldown_until,
        )

    append_history(
        {
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
            "action": "grade_experiment",
            "experimentId": exp_id,
            "requestedVerdict": verdict,
            "effectiveVerdict": effective_verdict,
            "reward": round(reward, 3),
            "observed": obs,
            "learning": learning,
        },
        history_path=history_path,
    )
    print(f"GRADED {exp_id} => {effective_verdict} (reward={round(reward, 2)}, arms updated={len(affected_arms)})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Agentic Content OS Policy Engine")
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_PATH)
    parser.add_argument("--graveyard", type=Path, default=DEFAULT_GRAVEYARD_PATH)
    parser.add_argument("--history", type=Path, default=DEFAULT_HISTORY_PATH)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="Validate state/arms.json integrity and zero PII")
    sub.add_parser("status", help="Show Exploit/Explore rankings and experiment status")

    p_breaker = sub.add_parser("breaker", help="Check, trip, or reset the heavy-production circuit breaker")
    p_breaker.add_argument("--zero-engagement-streak", type=int, default=None)
    p_breaker.add_argument("--zero-growth-days", type=int, default=None)
    p_breaker.add_argument("--reset", action="store_true")
    p_breaker.add_argument("--reason", default=None)

    p_grade = sub.add_parser("grade", help="Grade an experiment and update arm posteriors")
    p_grade.add_argument("exp_id")
    p_grade.add_argument("--verdict", choices=VALID_VERDICTS, required=True)
    p_grade.add_argument("--learning", required=True)
    p_grade.add_argument("--impressions", type=int, default=None)
    p_grade.add_argument("--clicks", type=int, default=None)
    p_grade.add_argument("--activations", type=int, default=None)
    p_grade.add_argument("--conversions", "--paid", dest="conversions", type=int, default=None)
    p_grade.add_argument("--zero-engagement", action="store_true", help="Allow early KILLED override once impressions >= earlyWarnMinViews with zero total engagement")
    p_grade.add_argument("--force", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "validate":
        return cmd_validate(args.state)
    if args.command == "status":
        return cmd_status(args.state)
    if args.command == "breaker":
        return cmd_breaker(
            zero_engagement_streak=args.zero_engagement_streak,
            zero_growth_days=args.zero_growth_days,
            reset=args.reset,
            reason=args.reason,
            state_path=args.state,
            history_path=args.history,
        )
    if args.command == "grade":
        return cmd_grade(
            exp_id=args.exp_id,
            verdict=args.verdict,
            learning=args.learning,
            impressions=args.impressions,
            clicks=args.clicks,
            activations=args.activations,
            conversions=args.conversions,
            force=args.force,
            zero_engagement=args.zero_engagement,
            state_path=args.state,
            graveyard_path=args.graveyard,
            history_path=args.history,
        )
    return 2


if __name__ == "__main__":
    sys.exit(main())
