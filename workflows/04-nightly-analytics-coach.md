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

Step 2 — Update `HOOK_LAB.md`:
- Update the Active Hook Performance Log with fresh numbers.
- For posts that have crossed the `48h` finalization window, assign an objective verdict (`HIT`, `ITERATE`, or `FLOP`) based on your channel benchmarks (reach, shares/saves, DM triggers, UTM clicks).
- Keep early (<24h) posts marked as interim/watching unless there is an obvious structural failure.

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

Step 4 — Emit Tomorrow's #1 Hook / Queue Adjustment:
- Identify the single clearest pattern separating today's winners from losers (e.g., format fatigue, visual Frame-0 lift, topic breadth vs niche).
- Append a crisp 3-line entry to `HOOK_LAB.md` Section 4 naming **tomorrow's #1 concrete hook or queue-rebalance adjustment** for Workflow 02 to execute in the morning.
```
