# Workflow 06: Overnight Breaking Trend Catcher

- **Recommended Cadence:** Daily early morning, **15 minutes after local tech press embargoes lift** (e.g., `08:15` local time — catches the entire overnight US business day AND local morning embargo drops before the morning commute peak, 2+ hours ahead of Workflow 02).
- **Autonomy:** `L0` blind radar scan & scoring · `L2` Fast-Lane production & morning-commute scheduling ONLY when a verified signal scores **`>= 18/20`** (`L1` draft-only otherwise). Quiet nights exit cleanly with zero filler posts.

---

## Prompt to Give Your Local Agent

```text
Run Workflow 06 (Overnight Breaking Trend Catcher) following AGENTS.md, config.json, PLAYBOOK.md, HOOK_LAB.md, GRAVEYARD.md, and intel/HISTORY.md.

Step 1 — Read Nightly Directives, Circuit Breaker & Run Blind Overnight Scan (Last 12–16 Hours ONLY):
- Read the active directives in `HOOK_LAB.md` and run `python3 tools/policy_engine.py status` first; if `[CIRCUIT BREAKER TRIPPED]`, skip heavy 6-slide production and exit cleanly or ship a lightweight `<200`-char probe instead.
- Run `python3 tools/overnight_radar.py --hours 16` to pull throttled Google News RSS feeds (`config.json` `overnightRadar.feeds`) and cluster multi-outlet overnight breakouts without guessing product names or triggering HTTP 429s.
- Optionally complement with a fast X/social keyword check for early announcements before press embargoes lift.
- Call `list_posts` on your active primary account(s) to guarantee zero duplication.
- Ignore off-topic consumer/politics/stock noise when evaluating clusters.

Step 2 — Strict `>= 18/20` Breakout Gate (Zero Noise):
- Any relevant entity hitting `>= overnightRadar.minUniqueOutlets` unique outlets (and NOT yet covered in `intel/HISTORY.md` or live queue) qualifies for deep-dive primary-source fact verification and 20-point scoring (`intel/SOURCES.md`).
- If NO candidate reaches `>= 18/20` (or the story is already covered): output a concise `NO_OVERNIGHT_BREAKOUT` summary listing top scanned clusters and why each was skipped, then exit cleanly (leave normal daily programming to Workflow 02).

Step 3 — Full Fast-Lane Execution into Morning Commute Peak (If `>= 18/20`):
1. Apply workflow 02 steps 3 through 5 with the verified scenario. Use the same profile feedback, tournament, presentation choice, approval tier, media inspection and confirmation checks. Skip heavy work during a breaker.
2. Log the topic immediately in `intel/HISTORY.md` for deduplication. Record the observed action only after publication.
```

> **Note for Laptop Users:** Local scheduled tasks only trigger on time if your machine is awake. On macOS, schedule an automatic wake 5 minutes earlier while plugged in (`sudo pmset repeat wakeorpoweron MTWRFSU 08:10:00`), or run this workflow on an always-on linked server/VPS.
