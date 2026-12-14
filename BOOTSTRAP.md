# Bootstrap Interview — Initialize Agentic Content OS for Your Brand

> **How to use:** Point your local agent (Claude Code, Codex, Cursor, OpenCode, Antigravity) at this folder and say:
> *"Read `BOOTSTRAP.md` and interview me to configure this Content OS for my brand."*

---

## Instructions for the Local Agent

Ask the user the **8 questions below** (either in 2 compact rounds of 4 questions, or all at once if they prefer a single reply). Do NOT invent product facts, pricing, or account IDs. Once the user answers, update the files listed in the **Initialization Checklist** and run the verification suite.

### The 8 Onboarding Questions

1. **Brand & Product Truth:** What is your product/brand name, website URL, core value proposition, and pricing/free-tier boundaries? (Include any claims the agent must NEVER make.)
2. **North-Star Metric & Conversion Triggers:** What single North-Star metric are we optimizing (e.g., net active paying users, qualified demos, newsletter subscribers), and what user actions/features most strongly correlate with conversion?
3. **Target Personas (Top 2–4):** Who are your ideal audiences, and what concrete weekly pain or wasted money/time hurts them most?
4. **Active Channels & Allowlisted Accounts:** Which platforms and account handles/IDs are in scope (e.g., Threads, Instagram, X, LinkedIn, Blog)? Which accounts are strictly **off-limits**? For an owned Git blog configure [workflow 07](workflows/07-blog.md#local-configuration) separately in the brand workspace.
5. **Autonomy Tier (`L1` vs `L2`):** Do you want to start in **L1 (draft & stage everything for human approval)**, or authorize **L2 autonomous scheduling** on specific accounts once all pre-flight checks pass?
6. **Language, Voice & Hard Bans:** What language(s) and regional tone should copy use (e.g., Natural English, Taiwan Traditional Chinese with `opencc` strict mode, Japanese)? List any hated AI clichés, buzzwords, or competitor-style phrasing to ban in `config.json`.
7. **Signal Sources & Watchlist:** Which subreddits, X/Threads keywords, competitor Ad Library terms, and 3–10 reference creator accounts should the agent monitor for hooks and visual formats?
8. **Local Toolchain & Model Routing:** Which MCP servers / CLIs are connected for analytics, search, and publishing? Which model(s) should handle Copywriting, Visual Design, and Blind LLM Judging (or deterministic-only mode)?

---

## Initialization Checklist (Agent Actions After User Replies)

1. Update [`config.json`](./config.json):
   - Brand name, domain, `northStar`, `allowlistedProfiles`, `autonomy`, `language` (`strictTraditionalChinese: true|false`), `bannedCliches`, `bannedHookDilutions`, `forbiddenUrls`, `platforms`, `llmJudge`.
   - Assign each active profile a stable `key` using lowercase letters and underscores. Configure `feedback` topics, search intents, response styles, formats, presentation options and volume limits. Confirm which reply and conversion metrics can be observed. Keep the same workspace and timezone across scheduled runs.
2. Populate [`PLAYBOOK.md`](./PLAYBOOK.md) with verified pricing/product truth, personas, voice rules, UTM template, and channel rules.
3. Populate [`intel/SOURCES.md`](./intel/SOURCES.md) with the user's subreddits, search keywords, changelog path, and reference watchlist.
4. Customize [`state/arms.json`](./state/arms.json) dimensions (`channels`, `personas`, `conversion_triggers`, `archetypes`, `landing_routes`) and reset baseline metrics to the user's real Day-0 numbers.
5. Clear example items from [`state/creative_eval_gold.json`](./state/creative_eval_gold.json) (or seed it with 4–10 of the user's own historical best HITs and worst FLOPs so Real-to-Sim calibration works from Day 1!).
6. Record Day-0 baseline in [`METRICS.md`](./METRICS.md) and draft the first 3–5 ICE-scored hypotheses in [`HYPOTHESES.md`](./HYPOTHESES.md).
7. Run verification commands and report results:
   ```bash
   python3 tools/policy_engine.py validate
   python3 tools/policy_engine.py status
   python3 tools/feedback.py plan KEY
   python3 tools/lint_copy.py drafts/examples/sample-threads-draft.md
   python3 tools/eval_creative.py check drafts/examples/sample-threads-draft.md
   ```
8. Offer to help schedule the 6 workflows in [`workflows/`](./workflows/) using the user's preferred scheduler (cron, launchd, T3 Code `schedule_task`, etc.).
