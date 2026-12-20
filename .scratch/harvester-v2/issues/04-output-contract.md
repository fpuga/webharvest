# Output contract of the webharvest CLI

Type: grilling
Status: resolved
Blocked by: 01
Label: wayfinder:grilling

## Question

> Inputs from [Build the benchmark corpus](03-build-corpus.md): the corpus asserts the diagnostics `http_404`, `dns_error`, `waf_challenge`, `cloudflare_challenge`, `connect_timeout` and `image_evidence`, plus per-URL diagnostics during a crawl. Rename them here if needed and the manifest follows. Evidence the contract must cover:
>
> - AWS WAF now answers **HTTP 202** + `x-amzn-waf-action: challenge`, not 403. Cloudflare sends 403 + `cf-mitigated: challenge`.
> - Idera's 404 body is a 239 KB extractable page, so a 4xx status must suppress content.
> - Check marks are scored semantically (`yes`/`no`), so the contract only has to pick one unambiguous rendering per cell.

What exactly does `webharvest` emit and promise to its consumers (LLM agents in `wiki-ingest` and `deep-research`)? Per-page Markdown frontmatter fields (source URL, final URL after redirects, HTTP status, fetched_at, extractor/strategy used, title, author, date_published, date_modified, language…), run-level manifest/diagnostics (JSON? per-page status codes such as `ok`, `http_404`, `dns_error`, `waf_challenge`, `robots_disallowed`, `pdf_skipped`, `js_rendered_escalated`, `suspected_loss`, `image_evidence`), INDEX file, exit codes, stdout/stderr split, and command/flag surface (`single` vs. crawl, `--prefix`, `--max-pages`, `--download-images`, `--wayback`, `--render`…), aligned with the CLI conventions from 01. Must cover headless navigation failures explicitly (`net::ERR_NAME_NOT_RESOLVED`, `net::ERR_HTTP_RESPONSE_CODE_FAILURE` on empty-body 404s, bodies of 4xx pages never saved as content) and report which wait condition ended a render — see [Simon Willison tooling](09-simonw-tooling-relevance.md). Includes the 01 decisions on exit codes (0/1/2 vs `ExitCode` enum with `WARNING=3` for partial harvests), machine-readable output (`--output-mode text|json` + full output to disk with capped stdout summary), and global-option placement — see `../research/01-cli-conventions.md` "Decisions for the human" #4–#6.

> Note from [Package scaffolding decisions](08-scaffolding-decisions.md): run this session with `/domain-modeling` as well as `/grilling`, and **seed `CONTEXT.md`** with the glossary it settles (Harvest, Page vs. Document, Diagnostic and its taxonomy, Loss, Escalation, Snapshot, Case…). Logs are not diagnostics: per-page diagnostics are output data; `--log-level` (default `warning`) only debugs webharvest itself. The version (`webharvest.__version__`, manual SemVer) can be stamped into manifest/frontmatter; contract changes bump the minor and use a `BREAKING CHANGE:` commit footer.

## Answer

Resolved on 2026-12-12 in a grilling + domain-modeling session with the human. The glossary it settled is in `CONTEXT.md` (Harvest, Page, Requested URL, Discovered URL, Manifest, Outcome, Diagnostic, Render, Escalation, Loss; Snapshot and Case stay in `corpus/README.md`; no "Document" term). No ADR: every point is a reversible contract choice (minor bump + `BREAKING CHANGE:` footer). Split out: [Harvesting composite sources and the output layout](18-composite-sources.md), [Crawl scope, order and discovery options](19-crawl-scope.md), [Access options: user agent, rate limit, timeouts](20-access-options.md).

### Commands

- Subcommands `webharvest page URL… --out-dir DIR` (several URLs allowed) and `webharvest crawl URL --out-dir DIR`. `--out-dir` is a required option, not a positional. Shared options go after the subcommand (01, D6). Crawling is never the default: the agent picks a subcommand.
- **No `--output-mode`** (overrides 01's D5 recommendation): `manifest.json` on disk is the machine-readable output. Helper subcommands that query the manifest without `jq` are fog.

### Output directory

```text
DIR/
  manifest.json       # the single source of truth: one record per URL, failures included
  <slug>.md           # one per page with content, flat
  <slug>.images/      # NN-<basename>, numbered in order of appearance
```

- **No `INDEX.md`**: the stdout summary is the index, `manifest.json` the record. Nobody reads today's `INDEX.md` (grep of `wiki-ingest` and `deep-research`).
- One directory per URL instead of the flat layout stays open in ticket 18, to be judged after real runs.

### Page frontmatter

`url` (requested), `final_url` (after redirects, always present), `http_status`, `fetched_at` (UTC), `title`, `author`, `date_published`, `date_modified`, `language`, `extractor` (informative, documented as not stable), `diagnostics` (codes only, `[]` when none), `webharvest_version`; plus `wayback_url` and `captured_at` only when the content came from the Wayback Machine. A field that was not found is **omitted**, not `null`. Diagnostics are repeated from the manifest because the `.md` travels alone into the wiki sources. No per-date provenance in v2. No `rendered` field: it is a diagnostic.

### Manifest record

```json
{"url": "…", "final_url": "…", "origin": "requested",
 "outcome": "harvested", "http_status": 200, "file": "a.md",
 "diagnostics": [{"code": "image_evidence", "detail": "3 images inside a table"}]}
```

- `origin`: `requested | link | sitemap | iframe` (a link found in a rendered DOM is `link`).
- `outcome`: `harvested` (content on disk) | `failed` (the site or the network prevented content) | `skipped` (webharvest chose not to process it). `http_status` is `null` without an HTTP response; `file` is `null` unless harvested.
- A diagnostic is `{code, detail}`: `code` from a closed list documented in `--help`, `detail` free text. **No severity field**: the outcome gives it.
- Plus a run block (webharvest version, command, time, limits).

### Diagnostic codes

| Outcome   | Codes                                                                                                                                                         |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| failed    | `dns_error`, `connect_timeout`, `read_timeout`, `connection_error`, `tls_error`, `http_error`, `challenge`, `render_error`, `render_unavailable`, `no_content`, `wayback_unavailable` |
| skipped   | `robots_disallowed`, `unsupported_content_type`, `max_pages_reached`                                                                                            |
| harvested | `suspected_loss`, `image_evidence`, `rendered`, `wayback`, `image_download_failed`, `render_unavailable` (static content kept)                                   |

- **`http_error`** for any 4xx/5xx; the number lives in `http_status` (one owner, closed code list), the reason phrase and useful headers (`Retry-After`) in `detail`. Replaces the corpus' `http_404`.
- **`challenge`** for every WAF/anti-bot block whatever the status (AWS WAF 202 + `x-amzn-waf-action`, Cloudflare 403 + `cf-mitigated`); the vendor goes in `detail`. Replaces `waf_challenge` and `cloudflare_challenge`.
- The body of a 4xx/5xx or challenge response is never saved as content.
- A failed page may carry several diagnostics, one per attempt (`[http_error, wayback_unavailable]`).
- The corpus renames are follow-up work: [Rename the corpus diagnostic codes to the output contract](21-rename-corpus-diagnostics.md).

### Exit codes

| Code | Name             | When                                                                                                    |
| ---- | ---------------- | ------------------------------------------------------------------------------------------------------- |
| 0    | `SUCCESS`        | every requested URL harvested and no discovered URL failed                                              |
| 1    | `BUSINESS_ERROR` | no page harvested                                                                                       |
| 2    | `ANOMALY`        | invalid usage or configuration, internal error, `--out-dir` not writable, interruption (manifest still written with what was done) |
| 3    | `PARTIAL`        | some page harvested, and a requested URL was not harvested (failed **or** skipped) or a discovered URL failed |

Discovered URLs skipped by policy and diagnostics on harvested pages never change the code. Exit 3 is the default, with no flags to tune it (no `--on-warning-*`). Accepted risk: a docs tree with a broken link exits 3, because a dead link cannot be told from a masked block.

### stdout and stderr

- stdout: a text summary, one line per URL (outcome, file, URL, codes, short `detail` when useful), ordered failed → harvested with diagnostics → harvested clean → skipped; same-reason skips collapse to one line; capped (the number lives in the code and `--help`), failed and requested lines first; last line always the totals and the manifest path.
- stderr: only webharvest's errors and logs (`--log-level`, default `warning`); no per-URL progress.

### Render

- `--render auto|always|never` (default `auto`, `WEBHARVEST_RENDER`); the escalation trigger is an implementation detail. Browser path only as `WEBHARVEST_CHROME`, else the usual locations.
- `--render always` without Chrome exits 2 before any network work. `auto` without Chrome when the trigger fires adds `render_unavailable`: harvested if the static content is not empty, failed otherwise.
- Headless navigation errors map to the plain-fetch code when one exists (`net::ERR_NAME_NOT_RESOLVED` → `dns_error`), the `net::…` text in `detail`; a 4xx/5xx navigation response (including `ERR_HTTP_RESPONSE_CODE_FAILURE` on empty-body 404s) → `http_error`; otherwise and on wait timeouts → `render_error`.
- `rendered` `detail` reports the trigger and the wait condition that ended the render.
- The name `--render` was weighed against `--browser`, `--javascript` and `--headless`: it is the industry term and keeps one word for the flag and its diagnostics.

### Wayback

- `--wayback` (off by default, `WEBHARVEST_WAYBACK`), latest capture only (choosing a date is fog), with its own polite rate limit towards `archive.org`.
- Applies to every URL that would end `failed` **and** to `robots_disallowed`: the site's `robots.txt` governs our requests to that host, not archive.org's. Not to `unsupported_content_type` or `max_pages_reached`.
- Found: `harvested`, keeping the original diagnostic plus `wayback` (`[http_error, wayback]`); `http_status` and `final_url` keep describing the live site; frontmatter gains `wayback_url` and `captured_at`. Not found: `failed` with `wayback_unavailable` (`detail`: no capture, or archive.org failed).
- In `crawl` it fills holes for discovered URLs too, but discovery never follows links from captures.

### Check marks

A recognised positive marker → `✓`, a recognised negative marker → `✗` (what the bench pre-pass already writes and was measured with); an empty source cell stays empty (no invented `✗`); an unrecognised icon is kept as it is (text or `![alt](src)` placeholder).

### Images

- Without the flag, every image stays in place as `![alt](absolute-src)`.
- `--download-images` downloads the images left in the extracted body to `<slug>.images/NN-<basename>` and rewrites the link to the local copy with the original URL as title: `![alt](a.images/01-x.png "https://…/x.png")`. A failed download keeps the absolute URL and adds `image_download_failed` (`detail`: how many and why); the page stays harvested. The manifest does not repeat the image mapping.
- Inline `data:` images are **always** decoded to `<slug>.images/`, with or without the flag (no network cost, and base64 blobs would flood the Markdown), with the extension of their MIME type and no transcoding. Very large `data:` images are fog.
- Documentation: `--help` (owner of the output format) documents the `<slug>.images/` folder, including the always-saved `data:` images; `skills/webharvest/SKILL.md` tells agents to copy `<slug>.images/` together with `<slug>.md`.

## Comments

**2026-12-13, inputs from [Choose the extraction strategy](06-extraction-strategy.md).** No decision here is reopened and 06 adds no flag or environment variable. It fills fields this contract already has; whoever writes `--help` takes these as input.

- **Dates in ISO 8601.** `date_published` and `date_modified` are written as an ISO 8601 date-time with its offset when the source has one, else `YYYY-MM-DD`. A source value that does not parse as a date is not used (the field is omitted if no source has a valid one); human-readable dates are parsed only in unambiguous forms. Document the format in `--help`.
- **`extractor`** (informative, not stable): the stages actually used, including whether the main content (`CONTEXT.md`) was the page's marked region or the whole body, and the converter with its version, e.g. `main(main)+markdownify 1.2.4` or `main(body)+markdownify 1.2.4`.
- **`rendered` detail**: names the escalation signal that fired (`aria-busy`, `empty SPA root #app`, `near-empty main content`) besides the wait condition already agreed.
- **`suspected_loss` detail**: the detector's signals and values, e.g. `text coverage 0.52; li 123→22`.
- **Empty Markdown** converted from main content that has text is reported as `failed` with `no_content`; no new code.

**2026-12-20, from [ticket 29](29-render-escalation.md), approved by the human.** "Render" is amended for a failed render under `--render auto`: the page keeps its static content and is `harvested` with `render_error`, whose detail starts with the code the failure would have had (`dns_error: net::ERR_NAME_NOT_RESOLVED at …`, `http_error: 404 Not Found`, `challenge: …`), then the escalation signals; it fails, with `render_error` then `no_content`, only when the static content is empty. Before, it failed and lost the static content, unlike `render_unavailable`. With `--render always` the mapping above is unchanged: the page fails with the plain-fetch code. `render_error` therefore appears under both failed and harvested in the code table. A fetch code never appears on a harvested page.
