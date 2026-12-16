# Agentic Content OS — Self-Improving Content Iteration System for Local AI Agents

For text-only editors, [map narration, music and edit frames with librosa](./workflows/audio.md). For Reel animation, [install Lemo-Opuscar and choose a style](./workflows/animation.md). See [creative tests](./workflows/creative-tests.md) for 26 Traditional Chinese hook patterns, Reel comparisons, discovery and calibration from observed results. For multiple brands, see [tested local releases and brand isolation](./SYNC.md).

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

If your agent supports skills, [SKILL.md](./SKILL.md) routes requests to the relevant workflow. Follow the [feedback protocol](./PLAYBOOK.md#7-feedback-protocol) to record confirmed activity and rank alternatives. The starter profiles are placeholders. Plans stay local until an authorized integration runs the workflow.

### Step 3: Verify Local CLI Tools Work
Requires **Python 3.10+** (standard library only for core tools; optional `opencc` if you enable Traditional Chinese script auditing, optional Google Chrome for HTML-to-PNG carousel rendering):

```bash
python3 tools/policy_engine.py validate
python3 tools/policy_engine.py status
python3 tools/eval_creative.py check drafts/examples/sample-threads-draft.md --scenario teardown
python3 tools/eval_creative.py tournament drafts/examples/sample-tournament.md --scenario teardown --top 1
python3 tools/eval_creative.py calibrate
python3 tools/lint_copy.py drafts/examples/sample-threads-draft.md
python3 tools/feedback.py plan threads_main
python3 -m unittest discover -s tools
```

### Step 4: Connect Tools / MCPs & Schedule the 6 Cadence Workflows
Plug in whatever publishing/analytics MCPs or CLIs your local agent uses (e.g., social scheduler MCP, PostHog/GA4, Stripe, web search, image generation, browser tool), and schedule the 6 workflows in [`workflows/`](./workflows/):

| # | Cadence | Workflow Prompt | Purpose |
|---|---|---|---|
| 1 | Daily (early morning, post-embargo) | [`workflows/06-overnight-breaking-radar.md`](./workflows/06-overnight-breaking-radar.md) | Blind Google News RSS (`tools/overnight_radar.py`) + X overnight scan; exits quietly on calm nights or ships `>= 18/20` breakouts into morning commute |
| 2 | Daily (morning) | [`workflows/01-daily-signal-patrol.md`](./workflows/01-daily-signal-patrol.md) | Pull 24h metrics, answer comments (Breakout Mode first), compare eligible searches, reply tactics and daily limits |
| 3 | Daily (mid-morning) | [`workflows/02-daily-intel-and-produce.md`](./workflows/02-daily-intel-and-produce.md) | Obey `HOOK_LAB.md` Section 0 & Circuit Breaker, run `overnight_radar.py` + multi-source scan, run context-matched multi-hook tournament (`--scenario`), produce assets, rebalance live queue |
| 4 | 1–2× Weekly | [`workflows/03-weekly-browser-creative-sweep.md`](./workflows/03-weekly-browser-creative-sweep.md) | First-hand audit of watched creator accounts & Ad Library to extract visual/hook patterns |
| 5 | Nightly (optional; pause on low-volume accounts) | [`workflows/04-nightly-analytics-coach.md`](./workflows/04-nightly-analytics-coach.md) | Run 24h early-warning + Circuit Breaker checks, grade 48h posts (`HIT`/`FLOP`), mutate `HOOK_LAB.md` Section 0 directly, append to `state/creative_eval_gold.json` (low-volume brands can fold lightweight 48h backfill into Workflow 02 and keep deep reviews in Workflow 05) |
| 6 | 1–2× Weekly | [`workflows/05-cycle-review-and-calibrate.md`](./workflows/05-cycle-review-and-calibrate.md) | Grade experiments with Small-N + `--zero-engagement` guards, update 70/30 bandit weights, run `calibrate` to catch Real-to-Sim drift, plan next cycle |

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
| [`tools/`](./tools/) | Portable Python CLIs: `lint_copy.py`, `eval_creative.py` (scenario-matched hook diversity + `beats` + IG lint), `feedback.py` (observed actions and next tests), `policy_engine.py` (Beta-UCB + Circuit Breaker), `render_carousel.py`, `overnight_radar.py` + unit tests |
| [`workflows/`](./workflows/) | 6 copy-pasteable prompt specs for scheduled/manual agent runs |
| [`drafts/`](./drafts/) | Staged copy drafts, tournament variants, and examples |

---

## Why This Beats "Just Prompting an LLM to Write Posts"

1. **Structural Memory Without Context Bloat:** Winners live in `HOOK_LAB.md` and `state/creative_eval_gold.json`; losers get hard-blocked in `GRAVEYARD.md` and `config.json`, while older logs archive into `archive/` so agent context stays lean.
2. **Context-Matched Hook Diversity (No Single-Hook Mode Collapse):** `eval_creative.py` routes opening hooks by story scenario (`--scenario launch|myth|teardown|workflow|safety_trap|story`), enforces `>= 3` hook families per tournament, and penalizes both repeated opener stems (`REPEATED_OPENER_STEM`) and repeated hook families (`REPEATED_HOOK_FAMILY`—catching `"Stop → Don't → Never"` streaks even when the exact word changes), alongside a blind pairwise LLM judge calibrated against real `HIT vs FLOP` outcomes.
3. **Explore/Exploit With Circuit Breaker, Small-N & Attribution Guards:** `policy_engine.py` uses Beta posterior + UCB exploration while keeping untested `n=0` arms in Explore, protecting proven arms from premature `ITERATE` fatigue, tripping a 48h heavy-production Circuit Breaker on consecutive zero-engagement streaks, and mutating `HOOK_LAB.md` Section 0 nightly across isolated sessions.
4. **Breakout Mode & Operational Safety:** Hard allowlists, Zero-PII regex checks, untrusted-input rules, HTTP 200 URL checks, visual PNG/Frame-0 inspection, pre-retry `list_posts` idempotency, and a **Breakout Mode** (`>= 10K` views) that redirects capacity to harvesting warm comments & sequels instead of grinding cold backlog.
