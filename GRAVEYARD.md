# Marketing Anti-Patterns & Experiment Graveyard (`GRAVEYARD.md`)

Every killed experiment or proven conversion/reach trap is logged here with a **cooldown window** so the self-improving loop never wastes cycles repeating dead tactics.

**Mandatory Pre-Draft Rule:** Before drafting new content or designing a new experiment cycle, agents **MUST** read this file and avoid every active anti-pattern unless an explicit structural change (pricing, product UX, or channel algorithm) justifies re-opening it after cooldown expiry.

---

## Permanent Guardrail Anti-Patterns (Starter Defaults — Customize With Your Own Evidence)

| Date | Pattern / Tactic | Evidence | Rule Going Forward | Cooldown |
|---|---|---|---|---|
| Starter | **Self-centric / pricing-brochure social root posts** | Cold feed readers scroll past *"We launched X"* and pricing walls with near-zero engagement. | Enforce Reader-First Gate: zero brand/pricing pitch in Root; lead with reader pain or contrarian truth. | Permanent |
| Starter | **External URLs in Threads/X root posts** | Feed algorithms suppress outbound links in root posts. | Keep Root & Reply 1 link-free; place tracked UTM links strictly in the final reply (or omit links on pure-reach posts). | Permanent |
| Starter | **Blindly retrying a timed-out publish call without `list_posts`** | Buffered CLI/API runs can succeed silently after timeout, causing duplicate live posts. | Always call `list_posts` before EVERY publish or retry; prefer `scheduled` mode with a buffer. | Permanent |
| Starter | **Polite hook dilution, content-farm nouns, and blank fade-in Frame 0** | Soft openers and delayed fade-in video covers lose muted mobile scrollers in `<0.5s`. | Enforce `HOOK_LAB.md` Hook Craft Doctrine + Frame-0 `opacity: 1` giant poster standard. | Permanent |

---

## Killed Experiment Log (Appended Automatically by `tools/policy_engine.py`)

| Date | Experiment | Arms Affected | Why It Failed (Evidence) | Cooldown Until |
|---|---|---|---|---|
