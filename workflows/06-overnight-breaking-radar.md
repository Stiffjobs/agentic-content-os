# Workflow 06: Overnight Breaking Trend Catcher

- **Recommended Cadence:** Daily early morning, **15 minutes after local tech press embargoes lift** (e.g., `08:15` local time — catches the entire overnight US business day AND local morning embargo drops before the morning commute peak, 2+ hours ahead of Workflow 02).
- **Autonomy:** `L0` blind radar scan & scoring · `L2` Fast-Lane carousel production & morning-commute scheduling ONLY when a verified signal scores **`>= 18/20`** (`L1` draft-only otherwise). Quiet nights exit cleanly with zero filler posts.

---

## Prompt to Give Your Local Agent

```text
Run Workflow 06 (Overnight Breaking Trend Catcher) following AGENTS.md, config.json, PLAYBOOK.md, HOOK_LAB.md, GRAVEYARD.md, and intel/HISTORY.md.

Step 1 — Read Nightly Directives, Circuit Breaker & Run Blind Overnight Scan (Last 12–16 Hours ONLY):
- Read `HOOK_LAB.md` Section 0 (`Active Strategy Directives`) and run `python3 tools/policy_engine.py status` first; if `[CIRCUIT BREAKER TRIPPED]`, skip heavy 6-slide production and exit cleanly or ship a lightweight `<200`-char probe instead.
- Run `python3 tools/overnight_radar.py --hours 16` to pull throttled Google News RSS feeds (`config.json` `overnightRadar.feeds`) and cluster multi-outlet overnight breakouts without guessing product names or triggering HTTP 429s.
- Optionally complement with a fast X/social keyword check for early announcements before press embargoes lift.
- Call `list_posts` on your active primary account(s) to guarantee zero duplication.
- Ignore off-topic consumer/politics/stock noise when evaluating clusters.

Step 2 — Strict `>= 18/20` Breakout Gate (Zero Noise):
- Any relevant entity hitting `>= overnightRadar.minUniqueOutlets` unique outlets (and NOT yet covered in `intel/HISTORY.md` or live queue) qualifies for deep-dive primary-source fact verification and 20-point scoring (`intel/SOURCES.md`).
- If NO candidate reaches `>= 18/20` (or the story is already covered): output a concise `NO_OVERNIGHT_BREAKOUT` summary listing top scanned clusters and why each was skipped, then exit cleanly (leave normal daily programming to Workflow 02).

Step 3 — Full Fast-Lane Execution into Morning Commute Peak (If `>= 18/20`):
1. **Copy Tournament (Context-Matched Launch Hooks, Zero Opener Mode-Collapse):** Draft 3–5 competing variants spanning `>= 3` distinct hook families (`HOOK_LAB.md` Context → Hook Family Matrix — lead breaking launches with `news_shock` / `proof_number` / `contrarian_truth`, never default to repetitive imperative stems), run `python3 tools/eval_creative.py tournament <variants.md> --scenario launch --top 2 [--llm-judge]`, verify 100% factual accuracy against primary sources, and pass BOTH `python3 tools/lint_copy.py <final.md>` (exit 0) AND `python3 tools/eval_creative.py check <final.md> --scenario launch` (exit 0).
2. **Topic-Native Palette + Optional Image-Model Visual Accents:** Match the carousel color palette to the subject's signature brand color. When the launch/concept benefits from sculptural 3D/glass/isometric studio art, generate 1–2 zero-text, non-photorealistic visual accents on exact matching solid `#hex` backgrounds, inspect via image read, and composite them seamlessly inside bespoke `1080x1350` HTML/SVG slides (`python3 tools/render_carousel.py`). Visually inspect EVERY rendered `.png`.
3. **Zero-Duplicate Morning Publish:** Re-verify via `list_posts`, schedule with a short safety buffer (3–5 min) straight into the morning commute window, and log immediately in `intel/HISTORY.md` and `HOOK_LAB.md` so Workflow 02 automatically deduplicates later in the morning.
```

> **Note for Laptop Users:** Local scheduled tasks only trigger on time if your machine is awake. On macOS, schedule an automatic wake 5 minutes earlier while plugged in (`sudo pmset repeat wakeorpoweron MTWRFSU 08:10:00`), or run this workflow on an always-on linked server/VPS.
