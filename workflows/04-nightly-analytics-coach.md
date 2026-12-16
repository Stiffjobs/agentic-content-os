# Workflow 04. Nightly analytics coach

Run at L0. Use [04 context](../SKILL.md) and [recording rules](feedback.md#record-actual-work). Do not publish.

> **Cadence note (anti-bloat):** Standalone nightly execution is optional on low-volume accounts (1–2 posts/day). Low-volume brands can pause daily Workflow 04, run lightweight 24h/48h reconciliation and video cleanup at the start of Workflow 02, and reserve deep conversion/calibration reviews for twice-weekly Workflow 05.

## 1. Reconcile every confirmed action

- Run `python3 tools/feedback.py plan KEY` per active profile. Query recent posts, sent replies, incoming comments and delivery failures. Check the last 72 hours plus older pending items. Match by original timestamp and type against native history. Backfill confirmed sends that missed recording, including scheduled posts and approved replies. If the match is ambiguous, flag it and leave it pending.
- Collect cumulative 24-hour and 48-hour outcomes for cold replies, own comments, follow-ups and posts. Use the same observation window on both sides. Use time-filtered events or a saved snapshot. If only a later lifetime total is available, label the gap in `METRICS.md` and exclude it. Never guess missing responses, attribution or exposure.
- Preserve the pick action and original prediction on confirmed delivery. Use [creative tests](creative-tests.md) to include measured starts, held3, completed and reach where available. Do not infer missing counters.
- Record the snapshots. Rerun `plan KEY`. Check the count of matured actions against the source. Reconcile duplicates or incorrect tags against the original evidence before `--correct`. Include quiet posts and replies. Update the publication log in `HOOK_LAB.md` for posts.

## 2. Diagnose the failure before changing the test

For animated Reels match action.motion and the actual delivered file to the local project. Follow [publication recording](animation.md#回收) for confirmed deliveries, including backfills. Keep unconfirmed reservations out of training. Compare only matched styles or a controlled change of motion per [animation production](animation.md). For presenter projects verify the local speaker and voice against the delivered cut, keep the version tag and evaluate only same-window outcomes per animation.md. Review reelDiagnostics, discoveries and calibration per profile. Compare a weak opening against the later payoff, sharing and attributed outcomes. Treat the suggested next test as a hypothesis. Hold everything but the chosen variable fixed.

<a id="breaker"></a>
### Review the production pause

Keep the 12-hour distribution check. Diagnose timing, reach, posting frequency and audience before changing copy. An early warning alone never pauses production.

1. Reconcile all confirmed flagship deliveries in publication order across the brand and their due snapshots. Only a job authorized for every active profile can update a brand-wide pause. Run `python3 tools/feedback.py breaker threads_main ig_main` with the local keys. This reads local evidence without writing. Reconcile omissions against native history first.
2. Count each IG Reel or Threads carousel once, using the latest verified 24h or 48h observation. A still-young post is not due. Below `earlyWarnMinViews` (default 80), check distribution. An overdue missing snapshot, missing counter or insufficient exposure breaks the streak. Never join zeros across that gap. Verify external responses, likes and shares, plus IG saves and DM triggers. Exclude our follow-ups. Do not invent missing values. Check buyer outcomes separately.
3. Verify M consecutive **complete local days** with no follower growth, inbound DMs or conversions. Use the brand's definition and sources. Do not count partial or unknown days. Run `python3 tools/feedback.py breaker threads_main ig_main --zero-growth-days M --apply` with the verified number. When M is unknown, omit the growth argument for an armed account and keep any existing pause pending. Do not submit a hand-counted post streak. Default triggers are three consecutive eligible zeros or five confirmed zero-growth days. Never extend a running timer on replay.
4. During a real pause, only permitted short plain-text probes under 200 characters may be produced. Preserve approved queue items. After the full pause (default 48h), the same review can reopen production only with a verified post-trip plain-text response, save or DM, no negative signal on that probe, and verified M below its limit. Time alone never resets it. Keep a record of evidence and remaining gaps. A previous recovery starts a new post sequence.
5. If the timer expires between runs, the next authorized multi-profile workflow (01, 02, 04 or 05) reconciles outstanding observations and repeats this check before production decisions. Re-read status, then update the active directives. Never wait for another nightly cycle solely because of clock alignment. A Threads-only job may read the status but cannot reset the brand.

| Observation | Next test or repair |
|---|---|
| Missing tracking, reply delivery or attribution | Fix the measurement or delivery path. Keep the outcome unknown until verified. |
| Few eligible threads per scan | Change the search intent with topic and audience fixed. |
| No author responses in a measured patrol batch | Compare target freshness or audience first. Check whether the advice fit the original question. |
| Good prospects but generic responses | Replace one reply style or closing question. Check qualified conversations per send. |
| Late cold replies go quiet or earn complaints | Use the new ceiling. Review negative responses before resuming. Keep support separate. |
| Low reach after 12 hours | Test timing or spacing. Leave the hook ungraded when exposure is too low. |
| Adequate exposure, no external action, repeated openings or wrong buyer | Change the opening, or discard the off-buyer topic. Hold the other factors steady. |
| Hollow engagement (`check_topic_pull`: exposed post with likes only, zero saves/shares/replies/DMs) | Treat passive likes as zero pull. Diagnose topic breadth and reader payoff rather than blaming only the opener. |
| Two consecutive exposed posts with zero pull (`switch_topic_strategy`) | Pivot topic/angle/scenario immediately in `HOOK_LAB.md` active directives and shelve unscheduled drafts in the failing narrow track. Never wait for midterm review or force weak posts to finish an experiment grid. |
| Replies without a next step or no follower growth for 48 hours | Check the audience, offer and conversion path. Test one bottleneck. |

## 3. Recheck yesterday's decision

Run `plan KEY --rank` on yesterday's control and challenger with the newly matured results. Compare actual denominators, qualified actions, measured conversions and negatives. Record one verdict per test in the local decision log. Keep collecting if exposure, independent days or attribution are missing. If `plan KEY` raises `switch_topic_strategy`, pivot the next unscheduled slot to a broader high-pull topic/scenario immediately and shelve unscheduled drafts from the failing track instead of waiting for `minTrials` or the next scheduled review. If the challenger repeatedly loses on comparable opportunities, restore the control and choose a different single change. If both lose, test a new audience need. A bad outcome requires a diagnosis. A single weak observation cannot justify a permanent ban.

Rewrite the current row per profile and activity in `HOOK_LAB.md` active directives. Include the evidence, one change, what stays fixed, review time and rollback condition. Update the breaker status. Keep unresolved tests across sessions. Record confirmed recurring failures in `GRAVEYARD.md` with scope, expiry and the condition for reopening. Review the live queue for conflicts and pass changes to workflow 02.

## 4. Calibrate the copy scorer

Use observed 48-hour benchmarks to grade adequately exposed posts. Send finalized HIT and FLOP examples with complete metrics to the separate copy benchmark once per local slug. Keep ITERATE actions in feedback. Exclude unmeasured fields from claims. Avoid raw account or audience identifiers.

```sh
python3 tools/eval_creative.py log-outcome --id LOCAL_SLUG --file DRAFT \
  --platform PLATFORM --account official --verdict VERDICT --date PUBLISH_DATE \
  --views N --reach N --likes N --external-replies N --saves N --shares N \
  --dm-triggers N --utm-clicks N --levers LOCAL_LEVER
```

## 5. Keep active records small

- Update the same row per post. Preserve publication order, profile, slot, lever, exact sanitized opener, counts, publishing tags and short status. Only after reconciling the 48h observation with the local ledger and any applicable HIT/FLOP benchmark, end its status with `[48h:recorded]`. Never mark an estimate, open test or scheduled post complete.
- Replace current decisions in place, including patrol directives where used. Keep one rule per failure with scope, reopening condition and cooldown in GRAVEYARD. Use one aggregate row per date in METRICS. Keep detailed reasoning in dated reports. Never append nightly essays to the active files.
- Run `python3 tools/maintenance.py KEY --after-review` after updates, even on quiet nights. Use the authorized Instagram key or omit it for Markdown only. This rotates newly reviewed rows and catches up missed daily pruning. Preview Markdown with `python3 tools/rotate_logs.py`. Review warnings and resolve stale rows from evidence. Monthly files in `archive/` retain topics older than 21 days, scorecard rows and confirmed hooks older than 14 days, and explicitly closed hypotheses. Recent openings and the last ten confirmed mix entries stay active. Leave pending evidence and live restrictions intact.

Finish with the change in the primary metric, known gaps, tested reversals and tomorrow's decisions. Keep the local feedback store out of version control.
