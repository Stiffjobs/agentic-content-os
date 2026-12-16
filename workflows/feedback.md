# Feedback protocol

Use one stable, non-personal `key` per active allowlisted profile. Use the same machine timezone across runs. Keep a separate workspace per brand. Never reuse an old key for a new account. The local SQLite files in `state/` contain action categories, times and counts. Use a common persistent workspace for scheduled sessions. These commands neither fetch metrics nor publish.

## Decisions

Run `python3 tools/feedback.py plan KEY` per authorized profile. Check pending.due and warnings, verify actual delivery and snapshots, then rerun. Treat `check_topic_pull` (exposed post with likes only and zero measured saves/shares/replies/DMs) as weak topic pull, not just an opener miss; when two consecutive exposed posts have zero measured pull (`switch_topic_strategy`), pivot the next unscheduled slot to a broader topic/scenario and shelve unscheduled drafts in the failing track instead of forcing more posts to finish an experiment grid. Review topicSignals against real buyer needs. Check the local channel rules and active test. For post tournaments with only two eligible families use a third as a negative control that cannot advance. Match pending items to native history before starting. Review complaints before repeating a tactic. Check the graveyard, arm cooldowns, active test, breakout and breaker first. Remove blocked candidates.

Pass two or more feasible choices to `plan KEY --rank` as a JSON array. Start with the current control. Change one field and hold the account, context, time band and other choices steady. This read-only example compares answers to a buyer question.

```sh
python3 tools/feedback.py plan threads_main --rank <<'JSON'
[
  {"kind":"reply","source":"pain","topic":"scheduling","persona":"agency","target":"question","freshness":"fresh","style":"fix","close":"answer","length":"short"},
  {"kind":"reply","source":"pain","topic":"scheduling","persona":"agency","target":"question","freshness":"fresh","style":"example","close":"answer","length":"short"}
]
JSON
```

Save test.control, next, vary, basis, mode, predicted outcome and rollback condition. Use `test.next` on the next comparable opportunity. A probe collects evidence. Exploitation favors a supported option. Exploration samples alternatives at the configured share. If the task needs a fixed control for another test, keep it fixed. Record why any suggestion was infeasible. Never publish both variants to the same conversation. Record the control, challenger and success threshold before acting. Rotate comparable slots across days. Check that timing, exposure and the mix of buyers did not change before attributing a difference.

## Record actual work

Send a JSON array on standard input to `python3 tools/feedback.py record KEY`. Use the original action's ISO timestamp with seconds and offset as `at`. Include it again on each snapshot. Use the same zero-based `slot` for each action and all its observations when multiple actions of the same kind share a second. Where a patrol tool records replies, reconcile its ledger first. Keep scheduled factors with the draft until delivery. The example below illustrates the shape only. Never load sample rows as evidence.

```json
[
  {"at":"2026-01-02T09:00:00+09:00","kind":"scan","source":"pain","topic":"scheduling","persona":"agency","seen":12,"eligible":3},
  {"at":"2026-01-02T09:12:00+09:00","kind":"reply","source":"pain","topic":"scheduling","persona":"agency","target":"question","freshness":"fresh","style":"fix","close":"answer","length":"short"},
  {"at":"2026-01-02T11:00:00+09:00","kind":"post","topic":"scheduling","persona":"agency","scenario":"workflow","hook":"pain_question","format":"text_chain","presentation":"steps"},
  {"at":"2026-01-02T09:12:00+09:00","kind":"reply","hours":48,"responses":1,"author":1,"qualified":1,"negative":0},
  {"at":"2026-01-02T11:00:00+09:00","kind":"post","hours":48,"views":240,"responses":2,"qualified":1,"negative":0,"likes":5,"saves":2,"shares":1,"dms":1,"activations":1,"conversions":0}
]
```

- For ranking, omit `at`, `seen`, `eligible` and all outcomes. Get the persona from `state/arms.json`. Use the labels in `config.json` under `feedback` and `scoring.scenarioHookFamilies`. Add recurring buyer problems there as stable categories. Never use names, raw copy, URLs or remote IDs as labels.
- A scan covers one query intent, topic and persona. Count unique reviewed threads and those with a relevant unresolved need. Keep the search effort comparable. Record empty searches. Exclude outages.
- For replies, `source` is the query intent, `own` for incoming comments or `warm` for a returning conversation. Tag the original need and the actual response. Fresh means under two hours, active means older but still receiving replies. Use `older` otherwise. Count characters after trimming. Short is up to 50, medium up to 100, long above 100. Use `question` for a question close and `answer` otherwise.
- Posts use the actual hook family from the final check. Distinguish the channel format from how the evidence appears. A screen recording and a numbered walkthrough can both be a voiced Reel. Keep the first as `demo` and the second as `steps`.
- `responses` counts external replies to the action. `author` counts responses from the original author. `qualified` counts replies that describe a buyer problem, ask a specific next step or confirm a useful result. Exclude generic thanks, bots and your own replies. Count complaints or corrections as `negative`. Count only attributable high-intent DMs, activations and primary conversions. Do not assign overall growth to individual actions.
- `responses`, `qualified`, `negative` and post `views` must be known. Omit unavailable optional metrics. Keep unknown outcomes pending. Submit cumulative `hours` 24 and 48 separately. A replay is safe. For a verified tagging or measurement error, resubmit that full row with `--correct`. To fix a verified timestamp error use `--correct` with only `kind`, the old `at`, original `slot` and `moveTo`. This moves the action and its snapshots together. A collision or uncertain match needs reconciliation first.

## Read the evidence

Compare scans by eligible threads per reviewed thread first. Once every option has enough scans and mature replies, prefer outcomes per sent reply for the same search intent, topic and persona. Check for differences in style or timing before allocating more effort. Each mature action earns at most its strongest observed stage using `rewardWeights`. A qualified conversation or DM earns leading credit. An ordinary response, share or save earns a quarter of that. Negative feedback overrides credit. Views and likes give no points. Scores average across actions. Check `attributed` before interpreting conversions. A zero with no coverage says nothing about revenue.

Tune the windows, evidence floor and cold reply bounds in `config.json`. Defaults use 28 days for patrol and 84 days for less frequent posts. Require at least three mature actions across two days for a supported choice. Low-exposure posts inform distribution checks. They do not train hook selection. With no supported exact match, compare related options within the same target need or post scenario. Keep cold, own and warm replies separate. With two supported alternatives, `basis=pooled` guides the next test. Check `exact` before promoting any result to a rule. With one supported alternative, use it only to break probe ties. The exploration schedule counts confirmed actions of that kind across the account lifetime. Old results fall out of the scoring window. A recent run of misses removes old winning credit. These are observational comparisons. Validate the result on fresh opportunities.

For cold replies, compare the last few positions across fully measured days that reached the current ceiling. A day with too few suitable threads does not reset the limit. Overdue results hold back a recent increase. Early complaints pause the remaining allowance until final measurement. Increase the ceiling when those positions yield qualified outcomes on every day. Cut it after negative feedback or consistently silent tails. Today's confirmed sends reduce the remaining allowance. The minimum applies to the ceiling. Sending zero is always valid.
