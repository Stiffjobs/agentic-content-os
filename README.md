# Agentic Content OS — Self-Improving Content Iteration System for Local AI Agents

A drop-in, file-based, **Real-to-Sim-to-Real** content research, verification, publishing, and continuous iteration system designed for **any local agentic tool** (Claude Code, Codex CLI, Cursor, OpenCode, Antigravity, Windsurf, etc.).

Instead of letting an AI generate one-off generic posts from scratch every day, this system turns a plain Git repository into a **closed-loop growth engine**:
1. **Searches & scores fresh signals** from social platforms, communities, and your own product changelog with a 21-day deduplication ledger.
2. **Verifies every draft locally before publishing** using deterministic hard gates, language/hygiene linting, an offline empirical creative simulator, and a blind pairwise LLM tournament (with A/B order-swap bias cancellation).
3. **Learns from real 48-hour outcomes** by logging HITs and FLOPs into a zero-PII Golden Eval dataset, calibrating the offline critic against real-world drift, updating an Explore/Exploit (70/30) Beta-UCB bandit policy, and retiring losing tactics into a cooldown Graveyard.

---

## System Architecture (3 Nested Feedback Loops)

```
┌─────────────────────────────────────────────────────────────────────────┐
│  OUTER LOOP (Weekly / Twice-Weekly): Experiment & 70/30 Bandit Policy   │
│  HYPOTHESES.md → experiments/ → tools/policy_engine.py (Beta + UCB)     │
│  Small-N Starved Guard · Fatigue Detection · GRAVEYARD.md 30d Cooldown  │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │ allocates 70% Exploit / 30% Explore
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  MIDDLE LOOP (Daily): Search → Filter → Tournament → Produce → Rebalance│
│  intel/SOURCES.md (X / Reddit / Threads / Changelog / Watchlist)        │
│    → 20-pt Signal Rubric + 21d Dedup (intel/HISTORY.md)                 │
│    → Generate 3–6 Hook Variants → tools/eval_creative.py tournament     │
│    → tools/lint_copy.py + Fact Check + HTTP 200 UTM + Visual Inspection │
│    → Idempotent Publish (list_posts pre-check) + Live Queue Rebalance   │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │ publishes live posts (with UTMs / DMs)
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  INNER LOOP (Nightly 24h/48h): Real-to-Sim Calibration & Hook Lab       │
│  Pull 48h views/saves/shares/DMs/UTMs → update HOOK_LAB.md              │
│    → tools/eval_creative.py log-outcome → state/creative_eval_gold.json │
│    → tools/eval_creative.py calibrate (detect <80% drift → tune rules)  │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Quickstart (10 Minutes)

### Step 1: Clone (or Click "Use this template")
Clone the repository into your own local workspace:

```bash
git clone https://github.com/Stiffjobs/agentic-content-os.git my-content-os
cd my-content-os
```

### Step 2: Bootstrap With Your Local Agent
Open the folder in **Claude Code**, **Cursor**, **Codex**, **OpenCode**, or **Antigravity** and send this single prompt:

> Read `BOOTSTRAP.md` and `AGENTS.md`, then interview me to initialize `config.json`, `PLAYBOOK.md`, `intel/SOURCES.md`, and `state/arms.json` for my product/brand.

Your agent will ask you 8 targeted questions (product truth, North-Star metric, target personas, channels, banned clichés, watched reference accounts, and autonomy tier) and configure the entire repository for you.

### Step 3: Verify Local CLI Tools Work
Requires **Python 3.10+** (standard library only for core tools; optional `opencc` if you enable Traditional Chinese script auditing, optional Google Chrome for HTML-to-PNG carousel rendering):

```bash
python3 tools/policy_engine.py validate
python3 tools/policy_engine.py status
python3 tools/eval_creative.py check drafts/examples/sample-threads-draft.md
python3 tools/eval_creative.py tournament drafts/examples/sample-tournament.md --top 1
python3 tools/eval_creative.py calibrate
python3 tools/lint_copy.py drafts/examples/sample-threads-draft.md
```

### Step 4: Connect Tools / MCPs & Schedule the 5 Cadence Workflows
Plug in whatever publishing/analytics MCPs or CLIs your local agent uses (e.g., social scheduler MCP, PostHog/GA4, Stripe, web search, browser tool), and schedule the 5 workflows in [`workflows/`](./workflows/):

| # | Cadence | Workflow Prompt | Purpose |
|---|---|---|---|
| 1 | Daily (morning) | [`workflows/01-daily-signal-patrol.md`](./workflows/01-daily-signal-patrol.md) | Pull 24h metrics, answer comments, run value-first community replies |
| 2 | Daily (mid-morning) | [`workflows/02-daily-intel-and-produce.md`](./workflows/02-daily-intel-and-produce.md) | Scan X/Reddit/Threads/changelog, score & dedup signals, run creative tournament, produce assets, rebalance live queue |
| 3 | 1–2× Weekly | [`workflows/03-weekly-browser-creative-sweep.md`](./workflows/03-weekly-browser-creative-sweep.md) | First-hand audit of watched creator accounts & Ad Library to extract visual/hook patterns |
| 4 | Nightly (evening) | [`workflows/04-nightly-analytics-coach.md`](./workflows/04-nightly-analytics-coach.md) | Grade 48h posts (`HIT`/`FLOP`), update `HOOK_LAB.md`, append to `state/creative_eval_gold.json`, emit tomorrow's #1 hook tweak |
| 5 | 1–2× Weekly | [`workflows/05-cycle-review-and-calibrate.md`](./workflows/05-cycle-review-and-calibrate.md) | Grade experiments with Small-N guard, update 70/30 bandit weights, run `calibrate` to catch Real-to-Sim drift, plan next cycle |

---

## Repository Map

| Path | Role |
|---|---|
| [`AGENTS.md`](./AGENTS.md) | Universal agent operating rules (Tiered Autonomy L0/L1/L2, Pre-Flight Gates, Zero-PII, Zero-Duplicate, Model Routing) |
| [`CLAUDE.md`](./CLAUDE.md) | Pointer file so Claude Code loads `AGENTS.md` automatically |
| [`BOOTSTRAP.md`](./BOOTSTRAP.md) | 8-question interactive onboarding script for your local agent |
| [`config.json`](./config.json) | Single source of configuration for all Python verification & policy CLIs |
| [`PLAYBOOK.md`](./PLAYBOOK.md) | Product & pricing truth, conversion triggers, brand voice, UTM convention, channel & visual rules |
| [`METRICS.md`](./METRICS.md) | Longitudinal North-Star scorecard & funnel breakdown |
| [`HYPOTHESES.md`](./HYPOTHESES.md) | ICE-scored hypothesis backlog & live experiment tracker |
| [`HOOK_LAB.md`](./HOOK_LAB.md) | Opening-hook lever taxonomy, 4-Question Reference Dissection Doctrine, and nightly HIT/FLOP log |
| [`GRAVEYARD.md`](./GRAVEYARD.md) | Proven anti-patterns & killed experiments with cooldown windows |
| [`intel/`](./intel/) | Signal gathering sources (`SOURCES.md`), rotating formats (`POST_FORMATS.md`), 21-day dedup log (`HISTORY.md`) |
| [`experiments/`](./experiments/) | Pre-registered experiment specs (`TEMPLATE.md`, `exp-001.md`, ...) |
| [`state/`](./state/) | Structured bandit state (`arms.json`), Golden Eval dataset (`creative_eval_gold.json`), audit log (`policy_history.jsonl`) |
| [`tools/`](./tools/) | Portable Python CLIs: `lint_copy.py`, `eval_creative.py`, `policy_engine.py`, `render_carousel.py` + unit tests |
| [`workflows/`](./workflows/) | 5 copy-pasteable prompt specs for scheduled/manual agent runs |
| [`drafts/`](./drafts/) | Staged copy drafts, tournament variants, and examples |

---

## Why This Beats "Just Prompting an LLM to Write Posts"

1. **Structural Memory Without Context Bloat:** Winners live in `HOOK_LAB.md` and `state/creative_eval_gold.json`; losers get hard-blocked in `GRAVEYARD.md` and `config.json`, while older logs archive into `archive/` so agent context stays lean.
2. **Honest Real-to-Sim Calibration (No Fake Math):** `eval_creative.py` acts as a fast hygiene/structure gate + blind pairwise LLM judge calibrated against your own `HIT vs FLOP` outcomes (never overfitting single-post regexes, and explicitly separating text checks from visual cover craft).
3. **Explore/Exploit With Small-N & Attribution Guards:** `policy_engine.py` uses Beta posterior + UCB exploration while keeping untested `n=0` arms in Explore, protecting proven arms from premature `ITERATE` fatigue, surfacing `[ATTRIBUTION WARNING]` when downstream conversions are still `0`, and refusing to kill starved experiments.
4. **Breakout Mode & Operational Safety:** Hard allowlists, Zero-PII regex checks, untrusted-input rules, HTTP 200 URL checks, visual PNG/Frame-0 inspection, pre-retry `list_posts` idempotency, and a **Breakout Mode** (`>= 10K` views) that redirects capacity to harvesting warm comments & sequels instead of grinding cold backlog.
