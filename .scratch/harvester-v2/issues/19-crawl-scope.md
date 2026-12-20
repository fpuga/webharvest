# Crawl scope, order and discovery options

Type: grilling
Status: resolved
Blocked by: 04
Label: wayfinder:grilling

## Question

> Split out of [Output contract of the webharvest CLI](04-output-contract.md) on 2026-12-12, which fixed the `crawl` subcommand, the `origin` field (`requested | link | sitemap | iframe`), `max_pages_reached` as a `skipped` diagnostic and the exit-code rule for discovered URLs. Related to [Harvesting composite sources and the output layout](18-composite-sources.md): a source made of repo + site + docs may need several crawls or a different scope rule, so decide both with each other in view.

What does `webharvest crawl` visit, in what order, and up to where? Options on the table from 04 (proposals, not decisions):

- `--prefix URL`, defaulting to the "directory" of the seed's **final** URL (after redirects — the pgmig bug, ticket 03).
- `--max-pages N`: what counts towards it; default (today 40).
- `--max-depth N`: needed in v2, or fog?
- Order: breadth-first from the seed, sitemap URLs under the prefix first?
- Discovery always on (`sitemap.xml`, sitemaps in `robots.txt`, `<iframe>`/`<frame src>`, links from the rendered DOM after escalation) or switchable (`--no-sitemap`)?
- URL normalisation for de-duplication (fragment, host case, trailing slash, query parameters).

Check each against the corpus `discovery` cases (`corpus/manifest.yaml`).

## Answer

Resolved on 2026-12-20 in a grilling + domain-modeling session with the human, one question at a time, each point checked against the corpus' five `discovery` cases. Nothing was implemented: [Crawl and discovery](31-crawl-discovery.md) builds it (Comment there). "Crawl scope" added to `CONTEXT.md`. Opened on the way: [Revisit triggers from consumer runs](46-consumer-revisit-triggers.md). No ADR: every point is reversible. No `BREAKING CHANGE:` footer for the new code: no version has been published yet (the human).

### Facts checked (2026-12-20)

- **Links of the discovery snapshots** (`corpus/snapshots/`, captured 2026-12-11), resolved with `url.resolve` against `dom.base_url` by a scratch script, not committed:

| Case | Seed's final URL | `<a>` links in scope (static) | Other sources | `auto` escalates |
| --- | --- | --- | --- | --- |
| `redgate-sdc-docs-discovery` (≥30) | `/sdc`, 200, no redirect, no trailing slash | 3 under `/sdc` (18 in `rendered.html`) | `/sitemap.xml` 404, no `Sitemap:` in `robots.txt` (live) | no signal fires |
| `devart-docs-discovery` (≥60) | `/schema-compare-for-sql-server/` | 6 | `/sitemap.xml` is an index of 47 sitemaps; `/schema-compare-for-sql-server/sitemap.xml` holds 169 URLs with the 3 `must_include` (live) | yes (`#app`) |
| `xsql-helpstudio-iframe` (≥80) | `…/webframe.html` | 0 | iframes `webnav.html` → `webtoc.html` (86 links); the root `sitemap.xml` (91 URLs, live) lists no help page | yes (near-empty) |
| `pgmig-discovery` (≥4) | `/en/latest/` (302 from `/`) | 4 (15 before dropping fragments) | `sitemap.xml`: 4 unversioned URLs, outside the scope | no |
| `apgdiff-site-discovery` (≥15) | `/` | 17 + `images/screenshot.png` | `sitemap.xml`: 18 good URLs | no |

- **The "directory of the final URL" rule** (`harvest_web.py` lines 237–242 do the same) turns Redgate's `/sdc` into the whole host (`/home`, `/sdc16/…`, other products). A seed's own path is wrong for xSQL (`webframe.html` alone).
- **URL variants across all snapshots**, same-host links: 0 upper-case hosts; 11 `/x` + `/x/` pairs (Idera's 404 page); `/` and `/index.php` (apgdiff); 30 with a query, none in a discovery case's scope (Devart's `login.html?requestedUrl=`, `SetLanguage?returnUrl=`, ApexSQL's `?product=`, a `?2` cache-buster); `http://` links on an https page (Redgate's `/display/`, disallowed by its `robots.txt`).
- **Out-of-scope URLs** under decisions 1 and 2: Redgate 15 (other Red Gate hosts, `/home`, `/sdc16/release-notes-and-other-versions`, a Twitter iframe), Devart 3 pages (the product page, two tracking iframes) plus 46 other products' sitemaps, xSQL 0, pgmig 8 (the sitemap's 4, GitHub, PyPI, uv, Zensical), apgdiff 7 external.
- **`mimetypes.MimeTypes()`** (Python 3.14.2, the own table `image_files.py` already uses): `image/*`, `font/*`, `text/css`, `text/javascript`, `application/pdf`, `audio/*`, `video/*`, `application/zip`, Office and `epub` types as expected; `.php` → `application/x-httpd-php`; `.aspx`, `.jsp`, `.action`, `.gz` → `None`.
- **Consumers' caps**: `wiki-ingest` passes `--max-pages 30` (`references/tool.md:25`), `deep-research` 40 (`SKILL.md:108`), neither with a criterion. `skills/webharvest/SKILL.md` covers `page` only. A second run into the same `DIR` does not resume ([41](41-reused-output-dir.md)).
- **The Bash tool's limit** for an agent in Claude Code: 2 min by default, 10 min at most per call, as the tool's own description says in this session; not checked in Claude Code's documentation **(unverified)**.

### Decisions

1. **Default crawl scope**: the host of the seed's **final** URL, and as path its directory when the last segment has an extension (`…/webframe.html` → `…/`), else the path itself as a directory (`/sdc` → `/sdc` and `/sdc/…`). Compared by whole segments, never as a string prefix (`/sdc` does not cover `/sdc16`). `--prefix URL` replaces it under the same rules; the seed is harvested even outside `--prefix`; a `--prefix` that is not a valid http(s) URL exits 2 before any request.
2. **Normalisation before de-duplication and the scope check** (RFC 3986 §6.2.2, nothing that may change the resource): fragment dropped; scheme and host lower-cased; default port dropped; empty path → `/`; `%xx` in upper case (dot segments already go in `url.resolve`). The query is kept as written (not sorted, not filtered): sites that name pages by query keep them, traps are bounded by `--max-pages`. The trailing slash and index files are left alone. The scheme counts neither for the scope nor for de-duplication, and under an https seed an `http://` link on the scope's host is **rewritten to `https://`** before it is fetched (never the reverse; the human's choice over fetching it as written). The manifest's `url` is the normalised URL.
3. **Duplicates known after the fetch**: every page's normalised `final_url` joins the seen set, so a later link to it is not queued; a **discovered** URL whose `final_url` was already harvested in this harvest is `skipped` with a **new code, `duplicate`** (detail `same final URL as <url>`), no file, exit code unchanged (approved by the human). Same content without a redirect (apgdiff's `/` and `/index.php`) is harvested twice: body-hash de-duplication is fog. `page` is unchanged: two requested URLs that end in one place are both harvested. `<link rel="canonical">` is not used: pgmig's points to its 404 URLs.
4. **Discovery sources, always on, no flag**: `<a href>` → `link`, `<iframe src>`/`<frame src>` → `iframe`, sitemaps → `sitemap`. Each case needs a different one, and the only harmful source (pgmig's sitemap) is neutralised by the scope.
   - Sitemaps: the host's `/sitemap.xml` and `robots.txt`'s `Sitemap:` lines (read by `Robots`). From a sitemap index, a child sitemap is fetched only when its directory contains the scope or lies within it (Devart: one child of 47; a WordPress-style `/sitemap-1.xml` at the root still is). Sitemaps are not pages: not in the manifest; a failed one is an `info` log.
   - Discovery runs on every HTML page in scope, not only the seed; text pages stay leaves (35).
   - It reads the `Dom` that is extracted (the rendered one after a render); it causes no render of its own. Redgate is therefore not reached under `auto` (no signal fires on its static page): the skill tells agents to repeat a crawl of a JS-navigated site with `--render always` when it brings few pages. Revisit trigger: a real crawl that falls short that way and the agent cannot recover.
5. **Order: breadth-first**, one FIFO queue: the seed; its iframes, then its links in document order; then the sitemap's URLs in scope, in sitemap order, read after the seed because the scope depends on its final URL; then what each page discovers, at the tail. Rejected: sitemap first (its order is arbitrary and would fill the cap before the seed's own navigation), depth-first.
6. **`--max-pages`, default 40** (as today; the human's choice over 100). It counts every URL fetched as a page, the seed included, whatever its outcome (`harvested`, `failed`, `duplicate`, a fetched `unsupported_content_type`). Not counted: `robots_disallowed`, out-of-scope URLs, `robots.txt`, sitemaps, images, the Wayback attempt of a counted page, URLs skipped by extension (decision 7). At the cap, the rest of the queue in scope is `skipped` with `max_pages_reached` (04). **The skill (31) gives the criterion**: on `max_pages_reached`, read the skipped URLs in the manifest and decide by the task: a few needed pages → `webharvest page URL…` into a new `DIR`; the whole tree → the `crawl` again with a larger `--max-pages` into a new `DIR`; ask the human first when that means many more pages or minutes of waiting (31 words the threshold). **Resumption** (`--resume`, or reading an earlier manifest) is fog, with [41](41-reused-output-dir.md); trigger: a real crawl the agent had to repeat whole because it fell short.
7. **Non-page links, by the type `mimetypes.MimeTypes()` guesses from the URL** (Python's own table, the same on every machine; no hand-made extension list, no sniffing library, which would need the bytes):
   - fetched: `None`, the types the gate processes (HTML, XHTML, text pages: `media_type.py`), and `application/x-httpd-php` (the table's one trap, written by hand);
   - page resources, neither fetched nor recorded: `image/*`, `font/*`, `text/css`, `text/javascript`, `application/wasm`;
   - everything else (PDF, audio, video, archives, executables, Office, JSON, XML…) recorded unfetched as `skipped` with `unsupported_content_type`, detail `<type> by its extension, not fetched`, not counted towards `--max-pages`; the agent still learns that the tree links a PDF or a `.zip` (the human's split between documents and page resources).
   - Accepted risk: a `.png` URL that serves HTML is not discovered.
8. **A discovered URL in scope that redirects out of it is harvested anyway**; its links are resolved against its `final_url` and filtered by the seed's scope, so the crawl does not leave the tree. Login redirects stay in the map's fog.
9. **`--max-depth` is fog**: no case limits depth (Redgate needs 2–3 levels, xSQL 3), BFS plus `--max-pages` already cut at the deepest level reached, and "only the seed's links" is `page` on links the agent reads. Trigger: a real crawl where the agent needed only the first levels and got noise from deeper ones.
10. **Out-of-scope URLs are not recorded** (no code, no manifest change, no count). The agent finds a sibling tree (Redgate's `/sdc16/release-notes…`) in the seed's Markdown, whose links are absolute. `pgmig-discovery`'s `diagnostics_for: {…/configuration/: http_error}` cannot pass (the URL is out of scope, so never fetched); [33](33-webharvest-bench-subject.md) removes it and keeps `must_exclude` (Comment there).
11. **Glossary**: **Crawl scope** in `CONTEXT.md`. No entry for "seed" (Requested URL names it) nor for `duplicate` (a diagnostic code, `help diagnostics` owns it).
12. **Help**: `crawl --help` holds `--prefix` and `--max-pages` (default 40), the scope rule in two lines, one line on `max_pages_reached`, exit codes and topics; **no `WEBHARVEST_*` variable** for either option (per call); `help diagnostics` gains `duplicate`, the by-extension detail of `unsupported_content_type` and `max_pages_reached`; `help output` gets `origin`'s four values if missing. **Line caps, approved now**: `crawl --help`'s is its measured length rounded up to the next ten, at most 60 (`page`'s); `webharvest --help`'s goes from 30 to 40 only if the `crawl` line pushes it over; above that 31 stops and asks.

## Comments

**2026-12-20, from [Crawl and discovery](31-crawl-discovery.md).** The live corpus check of 31 corrects two facts of this Answer (its decisions stand): (1) Redgate's `/sdc` is reached without a render: the seed has 3 static links, but each page's static HTML links its part of the tree, so a static crawl reaches all three `must_include` pages and 70 pages with `--max-pages 150`; `--render always` finds more (92 URLs at a cap of 80; a whole section, 18 pages, only rendered), which the skill now says. (2) apgdiff's `/index.php` redirects to `/` today, so it is a `duplicate`, not the same content under two URLs. Decision 12's cap for `crawl --help` became 80 with the human's approval (73 lines measured).

**2026-12-20, from the code review of [Crawl and discovery](31-crawl-discovery.md).** Two decisions are widened, both by the human. Decision 4: the skill advises `--render always` both when a crawl brings few pages and for the whole tree of a site whose navigation JavaScript builds (Red Gate: 70 pages static, more than 90 rendered). Decision 6: the threshold left to the skill is a `--max-pages` above 200. Above it, the agent asks the human first. The human chose a page count over a time estimate.
