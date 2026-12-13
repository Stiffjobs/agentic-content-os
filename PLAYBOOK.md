# Distribution & Conversion Playbook (`PLAYBOOK.md`)

> Single Source of Truth for product facts, conversion economics, brand voice, UTM attribution, and channel/visual craft standards. Fill out via [`BOOTSTRAP.md`](./BOOTSTRAP.md).

---

## 1. Product & Pricing Truth (Hard Fact-Check Source)

> Agents MUST verify every capability, limit, and price against this table before drafting. Saying anything factually incorrect is a hard stop.

| Feature / Limit | Free | Starter | Pro |
|---|---|---|---|
| **Monthly Price** | `$0` | `$19 / mo` *(replace with real pricing)* | `$49 / mo` |
| **Trial** | — | `7-day free trial` | `7-day free trial` |
| **Core Limit 1 (e.g., Connected Accounts)** | `1` | `10` | `Unlimited` |
| **Core Limit 2 (e.g., Active Automations)** | `1` | `Unlimited` | `Unlimited` |
| **Key Paid-Only Features** | — | *(List exact paid unlocks)* | *(List Pro unlocks)* |

### Critical Economic Findings (Update From Real Data)
1. **Lead With Your Highest-Converting Billing Anchor:** *(Example: if Monthly converts 4× better than Yearly from free trial, always anchor copy on Monthly + Trial, never push annual upfront.)*
2. **Natural Paid Triggers:** To create real conversions rather than free-tier tourists, content must attract audiences who naturally cross at least one paid boundary within Week 1:
   - Trigger A: `2+` accounts / multi-channel workflow
   - Trigger B: `2+` concurrent automation rules / lead magnets
   - Trigger C: Team seats / client workspaces / API/MCP integration
3. **Never Claim Unverified Features (Product Guardrails):**
   - DO NOT promise features not yet shipped in production.
   - DO NOT fabricate customer quotes, fake user counts, or unverified time-saved claims.

---

## 2. Target Personas

1. **Persona 1 (`~40%` share — e.g., Solo Creator):** Core pain, workflow bottleneck, natural paid trigger.
2. **Persona 2 (`~25%` share — e.g., Small Brand / Founder):** Core pain, tool-cost overlap, natural paid trigger.
3. **Persona 3 (`~20%` share — e.g., Agency / Freelancer):** Multi-client governance, seats, natural paid trigger.
4. **Persona 4 (`~15%` share — e.g., AI / Technical Builder):** API/MCP automation workflows, natural paid trigger.

---

## 3. Brand Voice & Anti-AI Copy Rules

- **Write Like a Grounded Practitioner, Not a Brochure:** Short sentences, concrete verbs, exact numbers, honest trade-offs (admitting when Free or a competitor is enough builds trust).
- **Context-Matched Hook Diversity (Zero Single-Hook Mode-Collapse):** Route hooks by story scenario per [`HOOK_LAB.md`](./HOOK_LAB.md) (`launch` → `news_shock`/`proof_number`, `myth` → `contrarian_truth`, `teardown` → `proof_number`, `workflow` → `pain_question`, `safety_trap` → `imperative_stop`) and pass `--scenario` to `eval_creative.py`. Never repeat the same opener stem within 3 posts, never chain 3 consecutive posts in the same hook family, and cap `imperative_stop` (`Stop`, `Don't`, `Wait`, `拜託`) at `<= 1` per 3 posts.
- **Ban AI Clichés, Invisible Chars & Structural Tells:** Enforced programmatically via `config.json` and `tools/lint_copy.py` (blocks invisible Unicode `Cf`/NBSP chars, flags `"not just X, it's Y"` / uniform bullet walls / lone em-dash spam).
- **90/10 Value-First Split:** Lead 90% with genuinely useful workflows, real teardown numbers, or stealable freebies (checklists, scripts, prompts, templates). Introduce your product naturally in the final 10% (or omit it completely on pure-reach posts).

---

## 4. Channel Mechanics & UTM Standard

### Mandatory UTM Format
```
https://<your-domain>/<route>?utm_source=<platform>&utm_medium=organic&utm_campaign=<exp_nnn|organic_YYYYMMDD>&utm_content=<slug>
```
- **HTTP 200 Gate:** Always test every external link before scheduling (never link humans to POST-only endpoints or unintended 307 redirects).

### Text/Feed Channels (Threads / X / LinkedIn) — Reader-First Gate
1. **Zero Self-Centric Openers:** Cold readers do not know your brand and are not shopping for a pricing table. Never open a root post with *"We just launched..."* or *"Who shouldn't buy [Brand]?"*.
2. **Cold start.** Begin with lightweight plain-text tests under 200 characters. Compare other eligible formats after checking the breaker, distribution and qualified outcomes.
3. **Standalone Value in Reply 1:** Deliver an actionable checklist, workflow, or diagnosis worth saving even if the reader never buys.
4. **Link Hygiene & Post-Breakout Soft CTA Rule:** Keep Root and Reply 1 **100% link-free** (external links in root suppress algorithmic reach on Threads/X). Keep rising carousels **100% zero-link during their initial `< 24h` surge**; once a breakout post crosses `> 10K` views & `> 24h`, test appending a single natural Reply-3 soft CTA with a dedicated `utm_campaign=breakout_r3_test` answering the top comment friction.

### Short-Form Video / Reels + Comment-to-DM Funnel
- **Keep Organic Reels Tight (`<= 60s`, test `28–45s` cuts; HARD CAP `<= 1` Reel/Day/Account) & Run Pre-TTS Beat Gate:** Voiced, high-contrast, concrete utility or workflow teardown—never silent feature-announcement tours, and never schedule 2 organic Reels on the same day on one account (same-day double-posting cannibalizes reach). Before TTS, pass `python3 tools/eval_creative.py beats <script>` (Beat 1 `<= 3.0s`, no static beat `> 4.0s`, no 3-beat abstract run, echo a Beat-1 keyword in the final line for replay loops).
- **IG Caption Hygiene (`<= 5` Hashtags, One Ask, Zero Dead Links):** Keep `<= 5` topical hashtags strictly below the feed fold (zero filler tags like `#viral`/`#fyp`/`#reels`), zero unclickable URLs in captions, and **ONE primary ask** (checked by `eval_creative.py check`).
- **Single-Word DM Keyword:** Pair each video with one unmistakable, typo-proof keyword (`KIT`, `FLOW`, `SCRIPT`) delivering a real freebie in DM Step 1 and a soft trial/resource CTA button in DM Step 2 (keep button DM body under platform character limits, e.g., `<= 640` chars on Meta).
- **Follow-First Cue:** Remind viewers to follow first so automated DMs avoid Message Requests.

---

## 5. Visual Scroll-Stop Craft Standard (Carousels & Video Frame 0)

> On mobile feeds and profile grids, viewers decide in **0.3 seconds** whether to stop scrolling. Small centered text inside polite rounded boxes looks like a dull slide deck and dies on muted feeds.

### Carousel Slide-1 Scroll-Stop Cover (`1080×1350`, 4:5 Portrait)
1. **Minimal Hairline Chrome:** One thin top tag + slide index (`01 / 06`). Ban heavy pill clutter and `@handle` watermarks.
2. **Giant Full-Bleed 2–3 Line Poster Headline:** Ultra-bold (`900`), oversized vivid accent punchline line readable at `200px` thumbnail width (10–18 CJK chars or 6–12 short English words MAX).
3. **Zero Premature Spoilers:** 1-line concrete promise + **1 high-contrast visual proof anchor** (angled dark UI/terminal/chart/receipt card) — NEVER dump two essay boxes or spoil the answer on Slide 1.
4. **Anti-Template Craft, Topic-Native Palettes & Optional Image-Model Accents (Slides 2–6):**
   - **Topic-Native Color Palette:** Match the carousel palette to the subject's signature brand color when breaking down a specific launch/tool instead of forcing one repetitive color theme on every post.
   - **Hybrid Image-Model + HTML/SVG Compositing (Optional Flexibility):** When a launch or concept benefits from sculptural 3D/glass/isometric artwork, generate 1–2 **zero-text, non-photorealistic studio visual accents** (avoiding photorealistic AI humans to stay C2PA-safe) on an exact matching solid `#hex` background, inspect every generated asset visually, and blend it seamlessly (`radial-gradient` fade / `mix-blend-mode`) inside bespoke `1080×1350` HTML/SVG slides so all typography and diagrams stay razor-sharp vector text.
   - Render locally via headless Chrome (`tools/render_carousel.py`) and visually inspect EVERY PNG. Keep `@handle` watermarks off Slides 1–5; optionally add a subtle zero-URL bottom footer cue on the final slide so off-platform shares carry brand attribution.

### Video / Reel Frame-0 & Cover Standard (`1080×1920`, 9:16 Vertical)
1. **Zero Blank Frame 0 (`opacity: 1` at `f = 0`):** Headline and primary visual proof MUST render at full opacity on exact Frame 0 (use subtle scale slam `1.06 → 1.0`, never delayed fade-ins). Visually inspect both `frame0.png` and `seg0.png`.
2. **Optical Vertical Centering (Feed & Grid Safe Zone):** Center the opening poster block vertically in the optical center (`y = 355..1375` on `1920px` height) so it sits cleanly inside 9:16 Reels, 4:5 feed crops, and 1:1 profile grid thumbnails with zero headline clipping.
3. **One Unmistakable Visual Anchor:** Pair the oversized hook with ONE crisp high-contrast proof visual; keep secondary badges and CTA buttons out of Frame 0.

---

## 6. Community Engagement Patrol Rules

- **Freshness and tone.** Begin with fresh or active threads. Compare freshness within the same audience and need. Write like a concise peer (`25–55` chars in CJK or 1–2 crisp sentences in EN), avoiding consultant-lecture phrasing and unverified percentage guesses.
- **Zero-URL L2 Boundary:** Autonomous replies must be concise, conversational, genuinely helpful, and contain **zero URLs and zero sales pitches**. Any reply proposing a link or direct pitch stays **L1 (human approval)**.
- **Never Blind-Retry:** If a reply API call errors, read existing comments first to confirm it did not already post.

## 7. Feedback protocol

Use one stable, non-personal `key` per active allowlisted profile. Use the same machine timezone across runs. Keep a separate workspace per brand. Never reuse an old key for a new account. The local SQLite files in `state/` contain action categories, times and counts. Use a common persistent workspace for scheduled sessions. These commands neither fetch metrics nor publish.

### Choose the next action

Run `python3 tools/feedback.py plan KEY`. Match pending items to native history before starting. Review complaints before repeating a tactic. Check the graveyard, arm cooldowns, active test, breakout and breaker first. Remove blocked candidates.

Pass two or more feasible choices to `plan KEY --rank` as a JSON array. Start with the current control. Change one field and hold the account, context, time band and other choices steady. This read-only example compares answers to a buyer question.

```sh
python3 tools/feedback.py plan threads_main --rank <<'JSON'
[
  {"kind":"reply","source":"pain","topic":"scheduling","persona":"agency","target":"question","freshness":"fresh","style":"fix","close":"answer","length":"short"},
  {"kind":"reply","source":"pain","topic":"scheduling","persona":"agency","target":"question","freshness":"fresh","style":"example","close":"answer","length":"short"}
]
JSON
```

Use `test.next` on the next comparable opportunity. A probe collects evidence. Exploitation favors a supported option. Exploration samples alternatives at the configured share. If the task needs a fixed control for another test, keep it fixed. Record why any suggestion was infeasible. Never publish both variants to the same conversation. Record the control, challenger and success threshold before acting. Rotate comparable slots across days. Check that timing, exposure and the mix of buyers did not change before attributing a difference.

### Record actual work

Send a JSON array on standard input to `python3 tools/feedback.py record KEY`. Use the original action's ISO timestamp with seconds and offset as `at`. Include it again on each snapshot. The example below illustrates the shape only. Never load sample rows as evidence.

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
- `responses`, `qualified`, `negative` and post `views` must be known. Omit unavailable optional metrics. Keep unknown outcomes pending. Submit cumulative `hours` 24 and 48 separately. A replay is safe. For a verified tagging or measurement error, resubmit that full row with `--correct`. To fix a verified timestamp error use `--correct` with only `kind`, the old `at` and `moveTo`. This moves the action and its snapshots together. A collision or uncertain match needs reconciliation first.

### Read the evidence

Compare scans by eligible threads per reviewed thread first. Once every option has enough scans and mature replies, prefer outcomes per sent reply for the same search intent, topic and persona. Check for differences in style or timing before allocating more effort. Each mature action earns at most its strongest observed stage using `rewardWeights`. A qualified conversation or DM earns leading credit. An ordinary response, share or save earns a quarter of that. Negative feedback overrides credit. Views and likes give no points. Scores average across actions. Check `attributed` before interpreting conversions. A zero with no coverage says nothing about revenue.

Tune the windows, evidence floor and cold reply bounds in `config.json`. Defaults use 28 days for patrol and 84 days for less frequent posts. Require at least three mature actions across two days for a supported choice. Low-exposure posts inform distribution checks. They do not train hook selection. With no supported exact match, compare related options within the same target need or post scenario. Keep cold, own and warm replies separate. With two supported alternatives, `basis=pooled` guides the next test. Check `exact` before promoting any result to a rule. With one supported alternative, use it only to break probe ties. The exploration schedule counts confirmed actions of that kind across the account lifetime. Old results fall out of the scoring window. A recent run of misses removes old winning credit. These are observational comparisons. Validate the result on fresh opportunities.

For cold replies, compare the last few positions across fully measured days that reached the current ceiling. A day with too few suitable threads does not reset the limit. Overdue results hold back a recent increase. Early complaints pause the remaining allowance until final measurement. Increase the ceiling when those positions yield qualified outcomes on every day. Cut it after negative feedback or consistently silent tails. Today's confirmed sends reduce the remaining allowance. The minimum applies to the ceiling. Sending zero is always valid.
