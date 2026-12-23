# Benchmark corpus

Real pages that broke `harvest_web.py`, webharvest's predecessor, in `database-diff-tools` (friction log, wiki log, rejected registry, git history, 2026-11-21 → 2026-12-09), plus a page that webharvest itself lost content from, a few control pages and real text pages (`text/plain`, `text/markdown`). Each case has concrete expectations taken from the captured page itself, its HTML or its text. The benchmark runner ([ticket 05](../.scratch/harvester-v2/issues/05-run-benchmark.md)) scores extractors against them. Built in [ticket 03](../.scratch/harvester-v2/issues/03-build-corpus.md).

| Path                   | Committed           | What                                                            |
| ---------------------- | ------------------- | --------------------------------------------------------------- |
| `manifest.yaml`        | yes                 | one entry per case: URL, failure patterns, status, expectations |
| `capture.py`           | yes                 | polite fetcher that (re)builds `snapshots/`                     |
| `snapshots/<case-id>/` | **no** (gitignored) | full third-party HTML, HAR, rendered DOM, `meta.json`           |

Full third-party pages are never committed, and the strings quoted from them in `manifest.yaml` are not under the project's license (see [License](../README.md#license)). Minimal hand-reduced fixtures per failure pattern belong to [ticket 07](../.scratch/after-prototype/issues/07-upstream-triage.md). `snapshots/` is deliberately **not** under `.cache/`, which `scripts/clean.sh --all` wipes.

## Capturing

```sh
uv run corpus/capture.py                    # every case without a snapshot yet
uv run corpus/capture.py ID [ID ...] --force   # recapture some cases
uv run corpus/capture.py --har                # + HAR and rendered DOM for `har: true` cases
```

- Sends webharvest's own browser headers (`BROWSER_HEADERS` in `src/webharvest/fetch.py`): a normal desktop-Chrome User-Agent and browser `Accept` headers.
- Checks `robots.txt` per host and records the result. A disallowed URL is not fetched; its `meta.json` records `error_kind: robots_disallowed`.
- Waits 5 s between requests to the same host and 2 s between Wayback availability lookups.
- Never evades a challenge. A 403/202 challenge page is saved as is, because it _is_ the expected diagnostic.
- The HAR is recorded with Playwright driving the local Chrome (`channel="chrome"`, same UA and `Accept-Language`, content embedded), and `rendered.html` is taken when webharvest would take it: with the network idle, or still busy a while after `load` (`wait_condition` in `meta.json` says which). The runner can replay it offline with `route_from_har`.

### `snapshots/<case-id>/`

| File                        | Content                                                        |
| --------------------------- | -------------------------------------------------------------- |
| `page.html`                 | raw response body of the case URL, whatever the status or type |
| `extra-<sha12>.html`        | body of each `extra_urls` entry (`meta.json` maps URL to file) |
| `page.har`, `rendered.html` | only with `--har` on `har: true` cases                         |
| `meta.json`                 | `page`, `extra[]` and `har` records, described below           |

Each `meta.json` record holds:

- `requested_url`, `final_url` and `redirects` (`[status, url]` per hop);
- `captured_at` (UTC), `user_agent` and `robots_allowed`;
- `status`, plus selected response headers: `server`, `cf-ray`, `cf-mitigated`, `x-amzn-waf-action`, `content-security-policy`, `location` and others;
- `bytes` and `sha256`;
- `error_kind` (`dns_error`, `connect_timeout`, `timeout`, `connect_error`, `network_error` or `robots_disallowed`) and `error`. It classifies the capture's own failure; it is not a contract diagnostic code;
- `wayback`: the closest Wayback Machine capture (`url`, `timestamp`, `status`) to the case's `incident.date`, or to now when it has none.

## Manifest format (`version: 1`)

```yaml
cases:
  - id: kebab-case-unique # also the snapshot dir name
    url: "https://…" # what the CLI would be asked to harvest
    kind: extraction | discovery | diagnostic | control | text-page
    patterns: [tag, …] # failure-pattern vocabulary below
    status: reproducible | changed | not_reproducible | control
    incident: {date: YYYY-MM-DD, ref: "where the pain was recorded"}
    har: true # optional: JS-relevant, record HAR + rendered DOM
    strict_csp: true # optional: CSP script-src without 'unsafe-inline'
    live_only: true # optional: cannot be scored from the snapshot alone
    extra_urls: […] # optional: also captured (frames, sitemap, 404 targets)
    max_pages: 200 # optional, discovery only: the crawl's --max-pages; the CLI's default without it
    wayback: "https://web.archive.org/…" # optional: period capture of a dead/changed page
    expect: {…} # below
    notes: free text
```

`status` values:

- `reproducible`: the recorded failure still happens on the 2026-12-11 snapshot with trafilatura 2.3.1 run with `harvest_web.py`'s flags.
- `changed`: the page or site changed. The case was kept with expectations for today's page, and the drift is described in `notes`.
- `not_reproducible`: the original failure no longer occurs. The case is kept as a regression guard, or, for diagnostics, as a conditional case.
- `control`: a page that trafilatura already handles, or a text page that webharvest keeps as served; it makes regressions visible.

A `text-page` case is a page served as a text page (`webharvest help text-pages`), so its `expect` describes what webharvest's text path writes. Only `webharvest@replay` harvests it: the bench decides by the captured `Content-Type`, as webharvest does, and every other config's assertions are `n/a` ([`bench/README.md`](../bench/README.md)). Built in [ticket 40](../.scratch/harvester-v2/issues/40-text-page-corpus.md).

### `expect` keys and matching rules

`bench/scoring.py` implements these, with `bench/markdown.py` and `bench/rows.py` (see [`bench/README.md`](../bench/README.md)). Unless stated otherwise:

- Assertions run against the Markdown **body**, without the frontmatter.
- **Plain matching** first removes Markdown backslash escapes (`\_` becomes `_`, `\<` becomes `<`), then collapses runs of ASCII whitespace to one space. It is case-sensitive. NBSP (` `) is _not_ normalised, because it is itself an assertion.
- **Visible text** is what a reader sees of a Markdown fragment: a link becomes its text, emphasis and code marks (`**`, `__`, `*`, `` ` ``) are dropped, then plain matching applies. A single `_` is kept, so `snake_case` survives.
- URLs are compared after resolving against the page URL as a browser does (`webharvest.url.resolve`, which keeps a URL without a host inside the archive when the page is a Wayback capture) and percent-decoding. A destination may be written `<…>` (spaces allowed) or bare with one level of balanced parentheses (`a_(1).png`), as CommonMark allows.
- Each expected item gives `pass`, `fail` or `n/a`. `n/a` is for an output the subject cannot produce at all; it is never a failure. A plain extractor produces no `diagnostic`, `diagnostics`, `diagnostics_for` or `discovery`, only the `metadata` fields it reports (below), and nothing for a `text-page` case.

| Key                                                        | Meaning                                                                                                                                                                                                                                                                                                                  |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `contains: [str]`                                          | each string occurs (plain matching)                                                                                                                                                                                                                                                                                      |
| `not_contains: [str]`                                      | none occurs (plain matching)                                                                                                                                                                                                                                                                                             |
| `regex: [re]` / `not_regex: [re]`                          | Python regex on the raw Markdown body, `re.MULTILINE`                                                                                                                                                                                                                                                                    |
| `images: [{alt, src}]`                                     | a Markdown image `![alt](src)` anywhere in the body, with that absolute src and that alt (`""` = any/empty; plain matching on both sides)                                                                                                                                                                                |
| `links: [{href, text?}]`                                   | a Markdown link or autolink (`<https://…>`) to `href`; with `text`, its visible text equals `text`'s                                                                                                                                                                                                                     |
| `code_blocks: [{lang?, contains}]`                         | a fenced block, indented or not, containing `contains` (plain matching); if `lang` is given, the first word of the fence's info string must be `lang` (case-sensitive), as CommonMark reads the language                                                                                                                 |
| `rows: [{label, columns, values}]`                         | semantic matrix row (see below)                                                                                                                                                                                                                                                                                          |
| `metadata: {title, author, date_published, date_modified}` | values the harvester must report in frontmatter/diagnostics: the reported title equals `title` (plain matching), and `""` expects none; the reported author contains `author`; a reported date starts with the `YYYY-MM-DD` given. Otherwise a field the subject reports empty fails; a field it cannot produce is `n/a` |
| `diagnostic: code`                                         | the page must be reported with this diagnostic and **no content**                                                                                                                                                                                                                                                        |
| `diagnostics: [code]`                                      | additional diagnostics expected _alongside_ content (e.g. `image_evidence`)                                                                                                                                                                                                                                              |
| `diagnostics_for: {url: code}`                             | per-URL diagnostics expected during a discovery run                                                                                                                                                                                                                                                                      |
| `no_content_from: [str]`                                   | text from an error/challenge body that must never appear as harvested content                                                                                                                                                                                                                                            |
| `discovery: {min_pages, must_include, must_exclude}`       | crawling from `url`, with the case's `max_pages`, harvests ≥ `min_pages` distinct pages by final URL, `must_include` among them; a `must_exclude` URL is in no record of the crawl, whatever its outcome                                                                                                                 |

**Matrix rows.** Comparison tables encode their cells as CSS icons, `<img alt>`, alt-less images, `td.checked` or div grids. How `webharvest` will write a check mark is decided in the [output contract](../.scratch/harvester-v2/issues/04-output-contract.md), so the assertion is semantic. Find the first row with `label`, whichever comes first in the body:

- **In a table**, a row whose first cell _with text_ contains `label`, because layout cells holding only icons may come first (Altova). Then read the cells under `columns`, in order. Each column is the header cell whose visible text equals its name, else the first one holding it as a whole word (`Pro` does not match `Professional`). The column names may sit in a body row above the matched one instead of the header row, as in tables with grouped headers (ApexSQL: vendors, then editions). The nearest row above that names every column is used, and the header row is the last candidate.
- **On a line outside a table** (a div grid), a line whose visible text starts with `label`, after any heading, quote or list prefix. Then read the markers after the label in the order of `columns`, which must therefore be the page's column order. First the cells on the label's line, separated by two or more spaces or a tab. Then one cell per following non-blank line, ignoring a list bullet before it (`- ✓`). Reading stops at the first line that is not a marker, and the columns left are read as empty.

Unquoted `yes`/`no` values are read as YAML booleans and mean the same. Marker words are compared case-insensitively, and a cell is a marker only if it holds nothing else:

- `yes`: the cell holds a positive marker (✓, ✔, ☑, ✅, `yes`, `true`, `x`, `included`), or only images whose alt or filename reads as yes/check/tick/bullet.
- `no`: the cell is empty, or holds only a negative marker (✗, ✘, ✕, ❌, `no`, `false`, `none`, `—`, `–`, `-`), images reading as no/none/cross/uncheck, or both. A negative word wins in an image name: `unchecked.svg` and `no-check.png` read as `no`.

A row passes only if every column matches. An all-blank row therefore fails as soon as any value is `yes`.

Diagnostic codes are the output contract's ("Diagnostic codes" in [ticket 04](../.scratch/harvester-v2/issues/04-output-contract.md); `webharvest help diagnostics` owns them). The cases use `http_error`, `dns_error`, `challenge`, `connect_timeout` and `image_evidence`. `challenge` covers every WAF or anti-bot block whatever the status, for example AWS WAF (403, or 202 with `x-amzn-waf-action: challenge`) and Cloudflare (`cf-mitigated: challenge`). The vendor goes in the contract's `detail`, which the corpus does not assert; each case's `notes` names it. The HTTP status of an `http_error` is not asserted either.

### Failure-pattern vocabulary

| Group                  | Tags                                                                                                                                                            |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Lists                  | `list-loss`, `link-list`, `nested-list-in-table`                                                                                                                |
| Sections               | `trailing-section-loss`, `middle-section-loss`, `collapsed-content`, `form-content-loss`                                                                        |
| Tables                 | `table-dropped`, `div-grid-matrix`; checkmarks: `table-checkmark-css-icon`, `table-checkmark-img-alt`, `table-checkmark-img-no-alt`, `table-checkmark-td-class` |
| Images                 | `image-dropped`, `image-evidence`, `lazy-image`                                                                                                                 |
| Code                   | `code-lang-lost`, `code-line-number-table`, `code-in-comments`, `nbsp-in-pre`                                                                                   |
| Links                  | `heading-anchor-rewritten`, `heading-self-link`, `permalink-anchor-leak`                                                                                        |
| Metadata               | `metadata-byline-author`, `metadata-date-modified`, `comment-metadata`                                                                                          |
| Rendering and boundary | `js-rendered`, `noscript-content`, `nextjs-ssr`, `nav-boilerplate`, `strict-csp`                                                                                |
| Platforms              | `confluence-scroll-viewport`, `zensical`                                                                                                                        |
| Discovery              | `discovery-js-tree`, `discovery-js-nav`, `discovery-iframe`, `discovery-redirect-base`, `discovery-sitemap-broken`, `discovery-asset-filter`                    |
| Access                 | `http-404-masked`, `dns-error`, `waf-challenge`, `cloudflare-challenge`, `connect-timeout`, `redirect-chain`                                                    |
| Text pages             | `own-frontmatter`, `frontmatter-only`, `agent-notice`, `byte-order-mark`, `crlf`                                                                                |

## Inventory (captured 2026-12-11)

`devart-docs-discovery` was recaptured on 2026-12-21, with its product sitemap added to its `extra_urls` ([ticket 33](../.scratch/harvester-v2/issues/33-webharvest-bench-subject.md)). The seven `text-page` cases were captured on 2026-12-21 ([ticket 40](../.scratch/harvester-v2/issues/40-text-page-corpus.md)), after a fetch with webharvest's `HttpxFetcher` the same day found each still serving what the ticket's candidate list says. `google-ai-forum-noscript-thread` was captured on 2026-12-23 ([ticket 55](../.scratch/harvester-v2/issues/55-render-worse-than-static.md)).

47 cases: 25 extraction, 5 discovery, 7 diagnostic, 3 controls (two dedicated controls plus the pgmig FAQ page) and 7 text pages. By status: 29 reproducible, 6 changed, 2 not reproducible and 10 control (the two dedicated controls, the Discourse thread and the seven text pages).

The statuses were cross-checked by the bench on 2026-12-11 (`harvest_web` row of the "Scorer validation" section in [`bench/RESULTS.md`](../bench/RESULTS.md)). It found two manifest errors, both fixed. `idera-wiki-turnstile` asserted only the challenge's `<title>` ("Just a moment"), while trafilatura harvests its body text ("Enable JavaScript and cookies to continue"). The `devart-docs-setting-data-sources` list regex required exactly one space after the bullet, which rejected htmd's valid `*   [Database]`. trafilatura cannot produce `date_modified`, so that assertion is `n/a`, not a failure ([`n/a` rule](#expect-keys-and-matching-rules)). As a result, `control-thebuild-retail-ddl` passes although the gap its `notes` record is real. On `bytebase-state-vs-migration-blog` and `thebuild-gucs-lock-timeout`, the missing `date_modified` is the only reproduced failure, and the check reads it as such (verified on the 2026-12-11 regeneration, [ticket 15](../.scratch/harvester-v2/issues/15-regenerate-bench-results.md)). Since 2026-12-22 Bytebase also asserts its headings, which `harvest_web.py` leaves linked to themselves ([ticket 53](../.scratch/harvester-v2/issues/53-zero-width-permalinks.md)).

| Kind       | Cases                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| extraction | Redgate SQL Compare (CSS-icon ticks), pgCompare product (changed) and pricing (JS-rendered prices), SDC data-types PNG, SCO switches (not reproducible), Devart editions (div grid) and ordering (JS-rendered), Devart docs data sources (link-only list), pgmig configuration (permalink leak) and reference/api (trailing section), pg-diff GitHub Pages (trailing section), Altova editions (alt-less tick images) and what's new (collapsed versions), ApexSQL product (`td.checked`) and KB switches (nested lists) via Wayback, PlanetScale (byline, anchors, **strict CSP**), Bytebase and The Build (`dateModified`), Enterprise Craftsmanship (diagrams, code languages, NBSP), PostgresAI (diagram, code language), Pyrseas and depesz (comments), Percona (`<ol>`, Crayon), apgdiff links, a Discourse thread served inside `<noscript>` |
| discovery  | Redgate SDC Scroll Viewport tree, Devart docs `rawNavData`, xSQL HelpStudio nested iframes, pgmig redirect base + broken sitemap, apgdiff asset filter                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| diagnostic | pgkit.dev DNS, Idera 404 (styled 239 KB body), wiki.idera.com Cloudflare challenge, 3 Quest/Toad AWS WAF challenges, diffy-pick TCP drop (not reproducible)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| control    | pgmig FAQ (Zensical), The Build _Retail DDL_, PostgreSQL `pg_dump` docs (CSP without `'unsafe-inline'` as well)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| text-page  | Claude Code's `.md` twin (Mintlify: own frontmatter without `title`, agent notice before the H1), Supabase's `.md` twin (agent notice), Claude Platform's `.md` twin (own frontmatter with `title`, MDX), uv's `llms.txt` (`text/plain`), RFC 9110 (UTF-8 BOM, leading blank lines), Gutenberg's _War and Peace_ (BOM, CRLF), a GitHub Docs file that is only frontmatter (`no_content`)                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
