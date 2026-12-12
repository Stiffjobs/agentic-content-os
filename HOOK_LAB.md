# Hook Lab & Viral Dissection Doctrine (`HOOK_LAB.md`)

Tracks active nightly strategy directives, opening-hook levers, viral reference dissections, and real 24h/48h HIT/FLOP performance so every isolated workflow session automatically inherits last night's winners, kills, and circuit-breaker state.

---

## 0. Active Strategy Directives (Auto-Updated Nightly — MANDATORY READ BY ALL WORKFLOWS)

> **Circuit Breaker Status:** `ARMED` *(Synced nightly via `python3 tools/policy_engine.py breaker`)*
> **Last Updated:** *(YYYY-MM-DD — rewritten nightly by `workflows/04-nightly-analytics-coach.md` whenever a 24h early-warning signal fires or a winning pattern breaks out. Workflows `01` and `02` MUST obey this block first.)*

1. **Target-Buyer Wallet Test (Hard Topic Filter):** Reject generic industry/tech gossip that your real buyers do not lose money or sleep over. Every candidate topic must pass: *"Would our primary ICP in `PLAYBOOK.md` actually save money, avoid a loss, or fix a painful workflow from this tonight?"*
2. **Cold-Start Dual-Track (`< 100` Followers):** On text/feed platforms (Threads/X), do not rely solely on polished 6-slide decks while cold. Pair flagship visual carousels with **1–2 daily `<200`-char plain-text operator hot takes** (zero URL, peer-to-peer math/contrarian truth, concrete reply question) to earn early replies and follows.
3. **Opener Diversity Guard:** Audit the last 5 rows of Section 3 before drafting—never reuse the exact same opening word/phrase in consecutive posts (cap any single opener template at `<= 2` in any rolling 7 posts).
4. **Daily Video Frequency Cap (`<= 1` Reel/Day/Account):** Never schedule 2 organic short-form videos on the same account in one calendar day (prevents same-day algorithmic cannibalization).
5. **24h Early-Warning Auto-Mutation & Circuit Breaker:** If any post hits `>= 80` views with `0` external engagement, or stalls `< 20` views after `12h`, mutate this section tonight—do not wait 48h. If `3` consecutive flagship posts get `0` external engagement or `5` consecutive days show `0` new followers & `0` conversions/DMs, trip `policy_engine.py breaker` and pause heavy production for 48h in favor of rapid lightweight A/B probes.

---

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
| `HL-09` | **Hard Imperative Shock Stop** | Urgent pattern-interrupt opener (*"Stop doing X before Y"*, *"Wait... X just replaced Y?"*) | IG Reels, Threads |
| `HL-10` | **Value-First Playbook + Live Freebie Demo** | Pure practitioner education delivering real tactics first + single-word DM freebie | IG Reels, Threads |

---

## 2. Hook Craft Doctrine (Mandatory Pre-Draft Gate)

> Whenever you dissect a viral reference video or post, **do NOT just copy its visual shell**. Extract *why the first 2 seconds stopped thumbs* and enforce that exact psychological tension in your adaptation.

### Mandatory 4-Question Viral Reference Dissection
Before writing a single line of adaptation, explicitly answer:
1. **Imminent Action / Loss Interrupted:** What is the viewer *about to do* or *actively wasting time/money on* right now? (e.g., `"Don't post until..."` interrupts posting.)
2. **Verb Force (Imperative Bite):** Is it a hard command or urgent warning (`Don't`, `Stop`, `Never`)? Your adaptation MUST preserve or exceed that verb force—never soften it into polite advice.
3. **Concrete Credibility Anchor:** What exact real noun, tool name, or number grounds the claim? (`5 free skills`, `$118/mo bill`, `99.1% non-followers`, `2.5M views`.)
4. **Speed to Open Loop:** How fast does it create tension + curiosity? Target **0–2.5 seconds**, zero throat-clearing, straight into Proof #1.

### Four Hard-Banned Hook Dilutions (Enforced by `tools/eval_creative.py`)
1. **Polite Dilution — BANNED:** Never soften `"Don't post until..."` into `"Just a quick reminder before you post"` or `"發 IG 前先停一下"`. Polite openers kill tension in `0.3s`.
2. **Content-Farm Fluff Nouns — BANNED:** Never use `"secret hack"`, `"must-watch"`, `"game-changer"`, `"神器"`, `"秘訣"`, `"必看"`. Name the exact real artifact instead (`checklist`, `GitHub toolkit`, `SKILL`).
3. **Abstract Speed Claims — BANNED:** Never promise `"10x faster"` or `"快一倍"`. Name the exact tedious manual work being eliminated.
4. **Branded Ad-Header Smell — BANNED on Organic:** Never stamp a brand logo header onto organic Frame 0 / Slide 1—unbranded 90/10 utility consistently outperforms branded pitch headers.

---

## 3. Active Hook Performance Log (Updated Nightly)

_Update every evening with real 24h/48h metrics. Once a post crosses `48h` (finalized), log its outcome into `state/creative_eval_gold.json` via `tools/eval_creative.py log-outcome`._

| Date | Account & Platform | Post ID / Link | Lever(s) | Opening Hook Summary | Views / Reach | Likes / Replies / Shares | Saves / DM Triggers | UTM Clicks & Verdict (`HIT` / `ITERATE` / `FLOP`) |
|---|---|---|---|---|---:|---|---|---|
| *(YYYY-MM-DD)* | `@yourbrand` Threads | `post_001` | `HL-06` | *(Replace after first live cycle)* | `0` | `0 / 0 / 0` | `0` | `PENDING` |

---

## 4. Nightly Analytics Coach Log (Tomorrow's #1 Hook Adjustment)

- **YYYY-MM-DD:** *(Appended nightly by `workflows/04-nightly-analytics-coach.md` — record the single highest-leverage hook/format adjustment for tomorrow's production cycle.)*
