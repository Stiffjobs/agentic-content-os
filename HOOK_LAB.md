# Hook Lab & Viral Dissection Doctrine (`HOOK_LAB.md`)

Tracks active nightly strategy directives, opening-hook levers, viral reference dissections, and real 24h/48h HIT/FLOP performance so every isolated workflow session automatically inherits last night's winners, kills, and circuit-breaker state.

---

## 0. Active Strategy Directives (Auto-Updated Nightly — MANDATORY READ BY ALL WORKFLOWS)

> **Circuit Breaker Status:** `ARMED` *(Synced nightly via `python3 tools/policy_engine.py breaker`)*
> **Last Updated:** *(YYYY-MM-DD — rewritten nightly by `workflows/04-nightly-analytics-coach.md` whenever a 24h early-warning signal fires or a winning pattern breaks out. Workflows `01` and `02` MUST obey this block first.)*

1. **Target-Buyer Wallet Test (Hard Topic Filter):** Reject generic industry/tech gossip that your real buyers do not lose money or sleep over. Every candidate topic must pass: *"Would our primary ICP in `PLAYBOOK.md` actually save money, avoid a loss, or fix a painful workflow from this tonight?"*
2. **Cold start.** Begin with short text probes on feed channels. Use [measured feedback](./PLAYBOOK.md#7-feedback-protocol) to choose volume and presentation. Skip weak opportunities.
3. **Context-Matched Hook Diversity Guard:** Never default to one hook family (such as `imperative_stop`: `"Stop!"`, `"Don't..."`, `"Wait..."`, `"拜託！"`). Pass `--scenario <launch|myth|teardown|workflow|safety_trap|story>` to `eval_creative.py check` and `tournament`, route the hook family to the scenario below, and audit recent rows of Section 3 (`REPEATED_OPENER_STEM` & `REPEATED_HOOK_FAMILY` penalize repeating stems within 3 posts, repeating any hook family 3× in a row, or using `imperative_stop` more than once in 3 posts).
4. **Daily Video Frequency Cap (`<= 1` Reel/Day/Account):** Never schedule 2 organic short-form videos on the same account in one calendar day (prevents same-day algorithmic cannibalization).
5. **24h Early-Warning Auto-Mutation & Circuit Breaker:** If any post hits `>= 80` views with `0` external engagement, or stalls `< 20` views after `12h`, mutate this section tonight—do not wait 48h. If `3` consecutive flagship posts get `0` external engagement or `5` consecutive days show `0` new followers & `0` conversions/DMs, trip `policy_engine.py breaker` and pause heavy production for 48h in favor of rapid lightweight A/B probes.

---

### Next tests by profile

Keep one current decision per active test. Compare the last prediction with the latest mature outcomes before replacing it. The defaults below are hypotheses. Use `feedback.py plan KEY --rank` to select the next feasible change.

| Profile and activity | Observed result and sample | Control | One change | Held fixed | Success and rollback rule | Review time |
|---|---|---|---|---|---|---|

## 1. Core Hook Lever Taxonomy

| Lever ID | Lever Name | Core Mechanics | Best Platforms |
|---|---|---|---|
| `HL-01` | **Stakes + Honest Confession** | Real measurable goal/stakes + candid failure or friction | Threads, X, LinkedIn |
| `HL-02` | **System / Blueprint List** | Clear outcome upfront + scannable step list + bookmark pull | X, Threads, Carousels |
| `HL-03` | **Visual Motion Pattern-Interrupt** | High-contrast 10–20s motion/UI demo paired with one concrete benefit | IG Reels, X Video |
| `HL-04` | **Transparent Cost / Pricing Math** | Honest teardown of tool-stack spend vs unified alternative | Carousels, Reels, Threads |
| `HL-05` | **Copy-Paste Technical / AI Recipe** | Concrete prompt, script, or automation workflow readers can steal immediately | Threads, X, IG Reels |
| `HL-06` | **Contrarian Truth / Platform Rule** | Debunking a costly myth or translating breaking algorithm/platform changes | Threads, X, LinkedIn |
| `HL-07` | **Editorial Explainer Reel + Giant Poster Frame 0** | <=60s voiced visual explainer with full-bleed Frame-0 poster + single-word DM freebie | IG Reels, Shorts, TikTok |
| `HL-08` | **Minimal Dark Wireframe Explainer** | Faceless black-canvas SVG diagram explainer with crisp bottom captions + evergreen DM keyword | IG Reels, X Video |
| `HL-09` | **Hard Imperative Stop** | Urgent pattern-interrupt opener ONLY for imminent costly mistakes / safety traps (`--scenario safety_trap`, e.g., *"Stop doing X before Y"*, *"Don't build X until..."*; max 1 in any 3 consecutive posts — never default to one repetitive opener) | IG Reels, Threads |
| `HL-10` | **Value-First Playbook + Live Freebie Demo** | Pure practitioner education delivering real tactics first + single-word DM freebie | IG Reels, Threads |

---

## 2. Hook Craft Doctrine (Mandatory Pre-Draft Gate)

> Whenever you dissect a viral reference video or post, **do NOT just copy its visual shell**. Extract *why the first 2 seconds stopped thumbs* and enforce that exact psychological tension in your adaptation.

### Context → Hook Family Routing Matrix (Zero Single-Hook Mode-Collapse)
Never force one formulaic opener (`"Wait..."`, `"Stop!"`, `"Don't..."`, `"拜託！"`) onto every post. Match the hook family to the story scenario via `--scenario` in `tools/eval_creative.py` (`SCENARIO_HOOK_MISMATCH` penalizes mismatches by `-4`, `REPEATED_OPENER_STEM` by `-5`, and `REPEATED_HOOK_FAMILY` catches `"Stop → Don't → Never"` / `"拜託 → 先別 → 別再"` same-family streaks even when exact words change). Use at least three distinct families that pass copy checks. In a two-family scenario the third is a contrast only. The CLI excludes mismatches and overused openers from selection when a scenario is supplied.

| Scenario (`--scenario`) | Preferred Hook Families (`config.json`) | Starting hypothesis | Avoid |
|---|---|---|---|
| **Breaking Launch / Platform Update** (`launch`) | `news_shock`, `proof_number`, `contrarian_truth` | *"Platform X actually just published..."*, *"Just dropped overnight..."* | Nagging imperatives (`Stop!`, `Wait...`, `拜託！`) |
| **Algorithm Myth / Pain Diagnosis** (`myth`) | `contrarian_truth`, `proof_number` | *"Hard truth: 9 out of 10..."*, *"Why your reach tanked..."* | Soft polite advice |
| **Tool Teardown / Cost Math / Proof** (`teardown`) | `proof_number`, `contrarian_truth` | *"We audited 20 posts in 7 days..."*, *"Tested 8 free tools..."* | Vague hype |
| **Workflow / Copy-Paste Recipe** (`workflow`) | `pain_question`, `proof_number`, `contrarian_truth` | *"Still pasting transcripts into ChatGPT?"* | Feature announcements |
| **Imminent Costly Mistake / Safety Trap** (`safety_trap`) | `imperative_stop`, `contrarian_truth` | *"Don't build your own DM bot before..."*, *"Never delete old posts..."* (max 1 in 3 posts) | Soft `"Just a quick reminder"` |
| **Founder / Operator Lesson** (`story`) | `contrarian_truth`, `proof_number`, `pain_question` | *"Real numbers from 30 days of..."* | Self-centric promos |

### Choose the proof before drafting

Use `config.json` → `feedback.presentation` to compare ways of showing the same evidence. Choose the channel format separately. Keep the proof constant when testing the hook.

| Situation | First thing the reader sees | What to test next |
|---|---|---|
| Launch | Old and new behavior side by side | Show the changed step in a demo |
| Myth | A counterexample to the belief | Show a verified result |
| Teardown | An itemized cost or time calculation | Compare the same task under two setups |
| Workflow | A stuck step followed by the fix | Demonstrate the action on screen |
| Safety trap | The specific costly mistake and its consequence | Show the prevention steps |
| Story | A concrete moment when a decision went wrong | Show what changed afterward |

### Mandatory 4-Question Viral Reference Dissection
Before writing a single line of adaptation, explicitly answer:
1. **Imminent Belief / Action Interrupted:** What is the viewer *about to do*, *assuming wrong*, or *actively wasting time/money on* right now?
2. **Tension Force (Matched to Scenario & Family):** Did you preserve crisp tension—disbelief for launches (`news_shock`), bluntness for myths (`contrarian_truth`), numbers for teardowns (`proof_number`), direct friction for workflows (`pain_question`), or imperative bite ONLY for costly mistakes (`imperative_stop`)—without polite throat-clearing?
3. **Concrete Credibility Anchor:** What exact real noun, tool name, or number grounds the claim? (`5 free skills`, `$118/mo bill`, `99.1% non-followers`, `2.5M views`.)
4. **Speed to Open Loop:** How fast does it create tension + curiosity? Target **0–2.5 seconds**, zero throat-clearing, straight into Proof #1.

### Hard-Banned Hook Dilutions & Hygiene Rules (Enforced by `tools/eval_creative.py` & `tools/lint_copy.py`)
1. **Polite Dilution — BANNED:** Never soften a hook into `"Just a quick reminder before you post"` or `"先停一下"`. Polite openers kill tension in `0.3s`.
2. **Content-Farm Fluff & AI Structural Tells — BANNED:** Never use `"secret hack"`, `"must-watch"`, `"game-changer"`, `"神器"`, `"秘訣"`, `"必看"`, `"not just X, it's Y"`, uniform bullet walls, or invisible Unicode chars (`ZWSP`/`NBSP`). Name the exact real artifact instead (`checklist`, `GitHub toolkit`, `SKILL`).
3. **Abstract Speed Claims — BANNED:** Never promise `"10x faster"` or `"快一倍"`. Name the exact tedious manual work being eliminated.
4. **Branded Ad-Header Smell — BANNED on Organic:** Never stamp a brand logo header onto organic Frame 0 / Slide 1—unbranded 90/10 utility consistently outperforms branded pitch headers.
5. **Pre-TTS Beat Gate & Sends/Reach Metric:** For voiced Reels, run `eval_creative.py beats <script>` before TTS (Beat 1 `<= 3.0s`, visual cut `<= 4.0s`, replay-loop keyword echo in final line). Log `sendsPerReachPct` (`shares / reach`) in `log-outcome` as your #1 organic reach diagnostic.

---

## 3. Active Hook Performance Log (Updated Nightly)

_Update every evening with real 24h/48h metrics. Once a post crosses `48h` (finalized), log its outcome into `state/creative_eval_gold.json` via `tools/eval_creative.py log-outcome`._

| Date | Profile key & platform | Local slot | Lever(s) | Exact first line | Views / Reach | Likes / Replies / Shares | Saves / DM Triggers | UTM Clicks & Verdict (`HIT` / `ITERATE` / `FLOP`) |
|---|---|---|---|---|---:|---|---|---|
| *(YYYY-MM-DD)* | [threads_main] Threads | `post_001` | `HL-06` | *(Replace after first live cycle)* | `0` | `0 / 0 / 0` | `0` | `PENDING` |

---

## 4. Nightly Analytics Coach Log (Tomorrow's #1 Hook Adjustment)

- **YYYY-MM-DD:** Profile, prior test, observed change with denominators, verdict, next action and review date.
