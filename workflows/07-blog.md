# Workflow 07 · Git blog

Use for a blog request or a review from 02/05. Only an explicit local `blog` object in config.json enables this channel. It has its own L1 approval. Social permissions never authorize a website release. The CLI has no commit, push, CMS or deploy step.

## Select a question

1. Read the local editorial guide, product facts, current directives, cooldowns and approval rules. Run `python3 tools/blog.py plan`. Check the site, unmerged work, open drafts, backlog and confirmed URLs for the same intent in each language. Reconcile any handoff before starting another copy. Propose a revision in place if the intent already has a page. The CLI creates new pages only.
2. Compare the backlog with verified buyer questions in the authorized profile plans and search queries where available. Prefer a specific decision close to the configured north star. Treat social traction as a lead and distinguish missing data from a zero. Preserve existing commitments, production pauses and the local time budget.
3. In `drafts/blog/SLUG/brief.md` record the intent, audience, evidence and date, one measurable action, planned comparison, proposed social angle and next review. Keep sources and cover prompts outside public copy. Never include personal data. Follow the site's editorial rules for titles, original examples, translations, proof, related reading and CTA. Give a short answer before the first section. Use the site's existing metadata and structured data support.

## Check and hand off

- Write one `drafts/blog/SLUG/LOCALE.md` per configured route. Each uses single-line frontmatter fields `title`, `excerpt`, `publishedAt` (proposed YYYY-MM-DD in brand time), positive `wordCount`, optional `coverImage` pointing to an existing public file. Use inline Markdown links to `/blog/related-slug` and the configured CTA. Check claims, translation parity, link destinations and permissions manually. Inspect any artwork. Keep internal links clean and use the brand's tracking parameters on outbound distribution.
- Run `python3 tools/blog.py check SLUG` offline then `python3 tools/blog.py check SLUG --online` against the authorized public site. The online check reads localized pages and the CTA. A missing article may return 200. Require the specified missing-page heading without a canonical or a real 404 for a new slug. Resolve ambiguous results. Test both locales with the site loader in an isolated copy. Apply all applicable brand preflight gates before staging.
- Show the exact files for approval. Only after human approval of this revision, use `python3 tools/blog.py stage SLUG --approved-sha256 DIGEST` on the proposed date. Use the digest from the reviewed check. Any text or date change needs review. This copies just the checked translations into the local site as one directory, never the brief. Inspect the diff and site tests. A local handoff, future date or backlog checkbox cannot establish publication. Use the site's separately authorized release process. Never retry an uncertain release blindly.

## Verify and learn

- After deployment verify the actual text and release date, then run `python3 tools/blog.py confirm SLUG --published YYYY-MM-DD`. Both local files and each public canonical and H1 must match. Only then mark the site backlog published and offer one useful table or checklist to workflow 02. Respect profile permissions and social tournament, URL, idempotency and approval gates there. No automatic reposts.
- At 7, 30 and 90 completed local days per locale, read `plan` for due entries. Use Search Console by canonical page for impressions and clicks and the brand's attribution source for unique visitors, activations, trials and paid conversions. Use cumulative windows [release day, release day + days), report coverage and source lag. Preserve first touch vs assisted conversion. Omit unavailable counts, defer incomplete collection, never write estimates.
- Run `python3 tools/blog.py observe SLUG LOCALE DAYS 'JSON_OBJECT'` with verified nonnegative counts only. Allowed fields are `impressions`, `clicks`, `visitors`, `activations`, `trials`, `paid`. Review the resulting `state/blog/SLUG/LOCALE-DAYS.json` against comparable pages at the same age. Record the decision in the brief. Check indexability first, then query fit, then CTA and activation. Decide whether to refresh one section, retain, or gather more evidence. Keep these observations out of social 24/48-hour scoring, volume, cooldowns and breaker state.

## Local configuration

Set `blog` only in an enrolled brand workspace. Required keys are `autonomy` (L1), `siteRoot` (absolute local checkout), `contentDir`, `publicDir` and `backlog` (paths relative to the site), `origin` (HTTPS), `routes` (locale to blog base path), `cta` (site path) and `minRelated`. For soft 404s set `notFoundHeadings` per locale. The backlog reader selects unchecked Markdown tasks containing a backticked slug in file order. Missing configuration keeps this workflow off.
