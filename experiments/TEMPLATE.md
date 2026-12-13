# EXP-NNN: <Short Experiment Title>

- **Status:** `DRAFTED` | `APPROVED` | `RUNNING` | `WON` | `ITERATE` | `KILLED` | `INCONCLUSIVE`
- **Owner Hypothesis:** `H-NNN` (from `../HYPOTHESES.md`)
- **Start Date:** `YYYY-MM-DD`
- **Review Date:** `YYYY-MM-DD` (minimum 4–7 days or sufficient exposure; never kill a starved test)
- **Channel(s):** `<threads | instagram | x | blog | plg>`

## 1. Hypothesis & Conversion Mechanism
- **Target Persona:** `<persona_key>`
- **Conversion Trigger Hit:** `<trigger_key>`
- **If-Then Statement:** If we publish/ship `<exact change>` for `<target persona>`, we will observe `<leading signal>` and `<downstream activation / conversion>`, because `<causal mechanism>`.

## 2. Exact Assets & Tracking
- **Draft Files:** `../drafts/...`
- **UTM URL:** `https://<domain>/<route>?utm_source=<platform>&utm_medium=organic&utm_campaign=exp_<nnn>&utm_content=<slug>`
- **Local tracking:** <profile key, action class and original timestamp>
- **Comparison:** <control, one changed factor, held context, minimum independent days>
- **Rollback:** <signal to restore control and when to review>

## 3. Pre-Registered Decision Rules
- **Success Criteria (`WON`):** `<concrete thresholds for leading + downstream conversion>`
- **Iterate Criteria (`ITERATE`):** `<partial signal threshold + what to adjust next>`
- **Kill Criteria (`KILLED`):** `<explicit failure threshold once minimum exposure is reached>`
- **Starved Threshold (`starvedMinImpressions`):** `<minimum impressions/clicks required before grading as KILLED>`

## 4. Results & Analysis

| Metric | Baseline / Control | Experiment | Delta | Notes |
|---|---|---|---|---|
| Impressions / Reach | — | — | — | |
| Replies / Saves / Shares | — | — | — | |
| UTM Clicks / Landings | — | — | — | |
| Core Activations | — | — | — | |
| North-Star Conversions | — | — | — | |

## 5. Verdict & Policy Engine Sync
- **Verdict:** Pending
- **Learning:** —
- **Sync Command:**
  ```bash
  python3 tools/policy_engine.py grade exp_<nnn> \
    --verdict <WON|ITERATE|KILLED|INCONCLUSIVE> \
    --learning "<concise takeaway>" \
    --impressions <N> --clicks <N> --activations <N> --paid <N>
  ```
