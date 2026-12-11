# Build the benchmark corpus

Type: task (AFK)
Status: resolved
Blocked by: —
Label: wayfinder:task

## Question

Assemble the benchmark corpus so extractors can be scored. From `database-diff-tools/meta/friction-log.md`, `wiki/log.md`, `wiki/rejected.md`, `sources/*.md` and `git log` of that repo, list every URL that caused harvesting trouble and, per URL, the concrete expected content (must-contain strings/structures, must-not-contain artefacts, expected metadata, expected discovery results such as "seed X must discover ≥ N pages incl. Y", or expected diagnostic such as "HTTP 404" / "DNS failure" / "Cloudflare challenge"). Decide and document the manifest format (e.g. `corpus/manifest.yaml`), capture full HTML snapshots into a gitignored snapshot dir (NOT plain `.cache/`: the adopted `scripts/clean.sh --all` convention wipes `.cache/` — pick e.g. `corpus/snapshots/` gitignored, or exclude it from `clean.sh`; see [CLI conventions](01-cli-conventions.md)) with capture date and Wayback URL when available, and record which cases are no longer reproducible (site changed/dead). For JS-rendered cases a plain HTML snapshot cannot reproduce the headless path: also record a **HAR** (own small Playwright script with `channel="chrome"`, replayable offline via `route_from_har`; gitignored like the snapshots) — see [Simon Willison tooling](09-simonw-tooling-relevance.md). Include at least one strict-CSP page if one exists among the cases. Add a few **control** pages trafilatura already handles well, so regressions are visible too.

## Findings

- **39 cases** in [`corpus/manifest.yaml`](../../../corpus/manifest.yaml); the format is documented in [`corpus/README.md`](../../../corpus/README.md).
  - By kind: 24 extraction, 5 discovery, 7 diagnostic and 3 control.
  - By status: 29 reproducible, 6 changed and 2 not reproducible, checked on 2026-12-11 with trafilatura 2.3.1 run with `harvest_web.py`'s flags.
  - Every expected string was copied from the page's own snapshot. A scratch evidence check confirmed that each one occurs in its HTML, that every reproducible case fails at least one assertion and that the controls pass.
- **Snapshots** are in `corpus/snapshots/<id>/` (gitignored; `.cache/` dropped from `.gitignore`).
  - Contents: `page.html`, any `extra-*.html`, and a `meta.json` with capture date, status, final URL, redirect chain, WAF/CSP headers, error kind and the closest Wayback capture.
  - They come from `corpus/capture.py`, a committed PEP 723 script: browser UA, robots.txt, 5 s per host, no challenge evasion.
  - The 6 JS-relevant cases also have a **HAR** plus rendered DOM (Playwright, `channel="chrome"`).
- **A root cause in the friction log was wrong.** The pgmig "Zensical pages skipped" entry (2026-11-27) was really an HTTP 404 masked as "No extractable content":
  - `https://pgmig.readthedocs.io/` 302-redirects to `/en/latest/`, whose links are relative.
  - `harvest_web.py` resolves them with `urljoin(seed_url, href)`, using the URL from _before_ the redirect, so it fetches `/configuration/` and gets a 404.
  - `sitemap.xml` and the `<link rel="canonical">` tags also point at those 404 URLs.
  - The only real Zensical extraction loss is the trailing `PgmigUnsupportedError` section on `/reference/api/`.
- **Sites have drifted, so diagnostics cannot rely on status codes alone.**
  - The Quest/Toad pages were HTTP 403 at incident time. They now return **HTTP 202** with `x-amzn-waf-action: challenge` and an AWS WAF `challenge.js` page.
  - The Idera 404 is a 239 KB styled page that trafilatura extracts ("Oops, we could not find that web page!"). A 4xx status has to gate extraction.
  - wiki.idera.com is a 403 with `cf-mitigated: challenge`.
- **What changed or no longer reproduces:**
  - Redgate product pages no longer extract empty. The CSS-icon tick cells are still blank, and the pgCompare pricing table still shows "Loading price" until JS runs.
  - Altova's ticks changed from SVG to alt-less lazy `<img>`; the cells are still blank.
  - The Confluence SCO "empty output" no longer reproduces; the page is kept as a regression guard.
  - diffy-pick.com answers again (its TCP-drop case is kept as conditional).
- **Strict CSP:** PlanetScale (`script-src 'self' 'nonce-…'`, with a HAR). postgresql.org (a control) also has no `'unsafe-inline'`.
- **Discovery seeds:**
  - Redgate SDC: 6 SSR links versus a lazy `/rest/scroll-viewport/1.0/tree/children?viewportId=…` tree.
  - Devart docs: 6 `<a>` links versus 168 hrefs in an inline `rawNavData` array; a sitemap is advertised in robots.txt.
  - xSQL HelpStudio: two levels of iframes, webframe → webnav → webtoc, with 86 pages.
  - apgdiff: the seed links `images/screenshot.png` directly.
- **Side observation (not scored; scoring is ticket 05):**
  - On these snapshots, trafilatura 2.4.0 fixes code-language hints (PostgresAI, Enterprise Craftsmanship), `#anchor`/¶ root rewriting (PlanetScale, pgmig) and Percona's `<ol>`.
  - It still fails on: tick and matrix cells, div grids, Devart's link-only list, trailing and collapsed sections (pg-diff, pgmig, Altova), ApexSQL tables and nested lists, byline author, `dateModified`, comment metadata, and Crayon code shown as tables.
- No exact Devart docs seed was recorded in the source repo. `https://docs.devart.com/schema-compare-for-sql-server/` was chosen because its nav links the `setting-data-sources.html` page named in the friction entry.

## Answer

The corpus is `corpus/manifest.yaml` (committed). Each case has an `id`, `url`, `kind` (extraction, discovery, diagnostic or control), failure-`patterns` tags, `status` (reproducible, changed, not_reproducible or control) and an `incident` reference. Optional fields are `har`, `strict_csp`, `live_only`, `extra_urls` and `wayback`. The `expect` block holds:

- `contains`, `not_contains`, `regex` and `not_regex`;
- `images` as `{alt, src}`, `links` and `code_blocks` as `{lang, contains}`;
- semantic `rows` (`label` + `columns` + `yes`/`no` values), so check marks can be scored however the output contract renders them;
- `metadata` (author, date_published, date_modified);
- `diagnostic`, `diagnostics`, `diagnostics_for` and `no_content_from`;
- `discovery` (`min_pages`, `must_include`, `must_exclude`).

The matching rules are fixed in `corpus/README.md`: body only, Markdown escapes removed, ASCII whitespace collapsed, NBSP kept, URLs resolved and percent-decoded.

Full snapshots, HARs and rendered DOMs are in the gitignored `corpus/snapshots/`, rebuilt by `corpus/capture.py`, together with capture metadata and Wayback URLs. The case list:

- **39 cases**: 29 reproducible, 6 changed, 2 not reproducible.
- **3 controls**: The Build _Retail DDL_, PostgreSQL `pg_dump` docs, pgmig FAQ.
- **Strict CSP**: PlanetScale.
- **5 discovery seeds**: Scroll Viewport, `rawNavData`, nested iframes, redirect-base, asset filter.
- **7 diagnostics**: DNS, styled 404, Cloudflare challenge, 3 AWS WAF 202 challenges, conditional TCP drop.

Key corrections for downstream tickets:

- pgmig's skips were masked 404s from resolving links against the pre-redirect URL, not a Zensical extraction bug.
- WAF blocks now arrive as HTTP 202 challenges.
- 404 bodies are large, extractable pages.

No reduced fixtures were made; per-pattern minimal fixtures belong to [07](07-upstream-triage.md).
