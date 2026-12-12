# Workflow 04: Nightly Analytics Coach (Real-to-Sim Inner Loop)

- **Recommended Cadence:** Daily evening (e.g., `22:00` local time)
- **Autonomy:** `L0` read-only pull + local ledger sync (no publishing)

---

## Prompt to Give Your Local Agent

```text
Run Workflow 04 (Nightly Analytics Coach) following AGENTS.md, HOOK_LAB.md, and GRAVEYARD.md.

Step 1 — Pull 24h & 48h Post Telemetry:
- Query real post metrics (`views`, `reach`, `likes`, `external replies`, `saves`, `shares`, `DM triggers`, `UTM clicks`) across all allowlisted profiles for posts published in the last 72 hours.
- Also check if any scheduled follow-up reply or DM automation failed silently and flag it immediately.

Step 2 — Update `HOOK_LAB.md` & Run 24h Early-Warning + Circuit Breaker Check:
- Update the Active Hook Performance Log (Section 3) with fresh numbers.
- For posts that have crossed the `48h` finalization window, assign an objective verdict (`HIT`, `ITERATE`, or `FLOP`) based on your channel benchmarks (reach, shares/saves, DM triggers, UTM clicks).
- **MANDATORY 24h Early-Warning Diagnosis (Do NOT wait 48h to react!):** Flag any of the following tonight:
  1. Any post `>= 80` views with `0` likes, `0` external replies, `0` shares, and `0` DM triggers;
  2. Any post `>= 12h` old stuck at `< 20` views (e.g., same-day cannibalization);
  3. Consecutive posts repeating the same opening word/phrase OR collapsing into the same hook family (e.g., repeated `imperative_stop` openers across consecutive posts);
  4. Topics failing the Target-Buyer Wallet Test;
  5. `0` author replies on yesterday's Community Patrol batch;
  6. `0` net new followers across 48h+.
- **Run the Hard Circuit Breaker:** Count consecutive zero-engagement flagship posts (`N`) and consecutive zero-growth days (`M`, zero new followers AND zero DMs/conversions), then execute:
  ```bash
  python3 tools/policy_engine.py breaker --zero-engagement-streak <N> --zero-growth-days <M>
  ```
  (If the breaker was previously `TRIPPED` and a lightweight probe just earned real replies, saves, or DMs, reset it via `python3 tools/policy_engine.py breaker --reset --reason "<what hit>"`.)

Step 3 — Close the Real-to-Sim Loop (`log-outcome`):
- For every newly finalized `48h+` `HIT` or `FLOP` not yet recorded in `state/creative_eval_gold.json`, run:
  ```bash
  python3 tools/eval_creative.py log-outcome \
    --id <unique_slug> \
    --file <path_to_draft.md> \
    --platform <threads|ig_reel|ig_carousel> \
    --account <official|secondary> \
    --verdict <HIT|FLOP> \
    --views <N> --reach <N> --likes <N> --external-replies <N> \
    --saves <N> --shares <N> --dm-triggers <N> --utm-clicks <N> \
    --post-id <id> --levers "<HL-XX>" --notes "<1-sentence why>"
  ```
- Verify zero PII was written.

Step 4 — Mutate SSOT Directives Directly (NEVER Leave Advice Only in Chat):
- Identify the clearest pattern separating winners from losers (format fatigue, off-ICP topic drift, opener monotony, same-day cannibalization, or visual Frame-0 lift).
- **Directly rewrite `HOOK_LAB.md` Section 0 (`## 0. Active Strategy Directives`)** with binding rules + current Circuit Breaker status so tomorrow's isolated `Workflow 01` & `Workflow 02` sessions automatically adapt without human nudging.
- If a clear anti-pattern caused a flop, append it directly to `GRAVEYARD.md` with a cooldown window.
- Also append a crisp 3-line summary to `HOOK_LAB.md` Section 4 and commit all updated ledgers.
```
