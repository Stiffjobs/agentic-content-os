# Workflow 05: Cycle Experiment Review, Bandit Update & Real-to-Sim Calibration

- **Recommended Cadence:** Weekly or twice-weekly (e.g., Mon & Thu afternoon)
- **Autonomy:** `L0` grading & calibration · `L1`/`L2` next-cycle staging per `config.json`

---

## Prompt to Give Your Local Agent

```text
Run Workflow 05 (Cycle Review, Bandit Update & Real-to-Sim Calibration) using [05 context](../SKILL.md).

Check [the production pause](04-nightly-analytics-coach.md#breaker) before queue decisions. Reconcile and review any expired pause within the authorized brand scope.

Step 1 — Funnel & Attribution Snapshot (Zero PII):
- Snapshot 7d/30d North-Star metrics, funnel cohort conversion rates, and per-campaign UTM attribution into `snapshots/YYYY-MM-DD.json` (zero emails/IDs).
- Update `METRICS.md` and `state/arms.json` (`northStar.baseline`, `goal.currentNewConversions`, `funnelBottlenecks`).
- When blog is configured, run `python3 tools/blog.py plan` and review due 7/30/90-day cohorts per workflow 07, separately from social grading.

Step 2 — Grade All Due Experiments (`policy_engine.py`):
- For each experiment in `state/arms.json` still running whose `reviewDate <= today`:
  - Compare observed results against its pre-registered Decision Rules in `experiments/exp-NNN-*.md`.
  - Run:
    ```bash
    python3 tools/policy_engine.py grade <exp_id> \
      --verdict <WON|ITERATE|KILLED|INCONCLUSIVE> \
      --learning "<concise causal takeaway>" \
      --impressions <N> --clicks <N> --activations <N> --conversions <N>
    ```
  - Where the brand CLI uses `--paid`, use that flag for attributed paid conversions. Use `--zero-engagement` only if supported by the local CLI.
  - Respect the Small-N Starved Guard: pass `--zero-engagement` ONLY when an experiment hit `>= earlyWarnMinViews` (default `80`) with literally zero likes/replies/shares/clicks/activations/conversions, and reserve `--force` for structurally broken formats.
  - Review Circuit Breaker trips in `state/policy_history.jsonl` and ensure the active directives in `HOOK_LAB.md` stays lean and reflects current cycle winners.
  - Verify killed experiments were appended to `GRAVEYARD.md` with a 30-day cooldown.
- Run `python3 tools/policy_engine.py validate` and `python3 tools/policy_engine.py status`.

Step 3 — Real-to-Sim Creative Simulator Drift Check (`eval_creative.py calibrate`):
- Run:
  `python3 tools/eval_creative.py calibrate [--llm-judge] --write`
- Inspect deterministic and (if enabled) blind LLM judge pairwise accuracy across all `HIT x FLOP` pairs in `state/creative_eval_gold.json`.
- **If overall OR any platform bucket (`>= 4` pairs) accuracy < 80% (`DRIFT DETECTED` / `BUCKET DRIFT DETECTED`):** Never let a high-scoring platform hide drift on another platform.
  1. Read every misclassified `HIT vs FLOP` pair carefully.
  2. Diagnose what changed in real audience response (e.g., a previously winning format fatigued, or a new visual/topic pattern broke out).
  3. **Anti-Overfit Rule:** NEVER hard-code single-post regex hacks just to push calibration above 80%. Only adjust general structural rules in `config.json` / `tools/eval_creative.py`, and remember deterministic text scores cannot see visual cover quality or topic breadth (pair with `--llm-judge` and visual PNG inspection).
  4. Recheck on a later held-out cohort. Report pair count, coverage and unresolved drift. Keep a change only if it also improves future decisions. Never repeatedly tune on the same examples to clear a threshold.

Step 4 — Context Hygiene & Plan Next 70/30 Exploit/Explore Cycle:
- Run [creative tests](creative-tests.md) per authorized profile. Review both tails and unclassified structures using workflow 03 on available permitted observations. Use read-only public research only where authorized. If unavailable, mark the gap. Compare discoveries against local controls, retire losing patterns and carry one candidate forward to workflow 02.
- Review the last four Reel compositions, including fixed local formats. Check visual repetition and qualified outcomes separately. Compare eligible motion alternatives with plan KEY --rank, holding other factors fixed. Carry forward one suitable direction and one distinct challenger.
- Check plan calibration against newly matured pairs, coverage and changes in real qualified outcomes. Keep the live weights computed from confirmed observations separate from the offline benchmark. Never edit shared code or manually increase a weight during a scheduled run.
- Revisit each decision in `HOOK_LAB.md` active directives against the following cohort. Separate cold, own and warm replies. Compare qualified actions per send, marginal yield of later replies and attributed conversions per post. Revert losses. Mark sparse or confounded tests inconclusive. Keep the change and its rollback rule only when fresh evidence supports it.
- For a recurring execution error, reproduce it in an isolated fixture, fix the owning rule or tool and run `python3 -m unittest discover -s tools`. Never relax the approval or pre-flight gates.
- Review expired cooldowns against the actual reopening criteria and arm state. Archive superseded details only after review. Keep active and permanent restrictions.
- Respect `[ATTRIBUTION WARNING]` in `policy_engine.py status`: if downstream activations/conversions are 0 across experiments, prioritize fixing your product/PLG conversion bottleneck before over-optimizing top-of-funnel social copy.
- Update each hypothesis in place with its verdict and next priority. Only for finalized experiments with no outstanding follow-up, end Status with `[closed:YYYY-MM-DD]` using the actual closure date. Leave unresolved INCONCLUSIVE cases open. Run [nightly rotation](04-nightly-analytics-coach.md#5-keep-active-records-small) after updates.
- Allocate 70% of next cycle's slots to Top EXPLOIT arms and 30% to Top EXPLORE arms (excluding any arm in active cooldown).
- Create a pre-registered spec `experiments/exp-NNN-<slug>.md` (from `experiments/TEMPLATE.md`), register it in `state/arms.json`, and run `python3 tools/policy_engine.py validate` (must exit 0).
- Write a concise cycle report in `reports/YYYY-MM-DD-cycle-XX.md` summarizing pacing, graded experiments, calibration accuracy, and any true hard blockers requiring human action.
```
