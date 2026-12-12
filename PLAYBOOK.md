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
2. **Cold-Start Dual-Track (`< 100` Followers):** Polished 6-slide decks alone can get scrolled past like ads on a 0-follower account. Pair flagship carousels with **1–2 daily `<200`-char plain-text operator hot takes** (real numbers, sharp trade-offs, zero links, concrete A/B question close) and enforce opener diversity (never repeat the same opening word in consecutive posts).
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

- **Freshness-First & Peer Tone (`>= 50%` `< 2h` Threads):** Prioritize fresh `< 2h` conversations (or active threads with ongoing replies) where the author is still online rather than 12–15h stale posts. Write like a concise peer (`25–55` chars in CJK or 1–2 crisp sentences in EN), avoiding consultant-lecture phrasing and unverified percentage guesses.
- **Zero-URL L2 Boundary:** Autonomous replies must be concise, conversational, genuinely helpful, and contain **zero URLs and zero sales pitches**. Any reply proposing a link or direct pitch stays **L1 (human approval)**.
- **Never Blind-Retry:** If a reply API call errors, read existing comments first to confirm it did not already post.
