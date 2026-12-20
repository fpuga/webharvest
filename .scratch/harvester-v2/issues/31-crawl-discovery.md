# Crawl and discovery

Type: task (AFK)
Status: resolved
Blocked by: 30, 19
Label: wayfinder:task

## Question

Add `webharvest crawl` and generic discovery.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Crawl scope, order and discovery options](19-crawl-scope.md) (the values); [Output contract](04-output-contract.md) (`origin`, `max_pages_reached`, exit codes for discovered URLs); the `discovery` cases of `corpus/manifest.yaml`.

Scope:

- `crawl.py`: `Frontier` (normalisation, de-duplication, `CrawlScope`, the requested vs. discovered origin, `max_pages_reached`) and `CrawlScope` with ticket 19's fields.
- `discover.py`: `links(dom)` (`<a href>` → `link`, `<iframe>`/`<frame src>` → `iframe`) resolved against `dom.base_url`; `sitemap_urls(body)`; sitemaps from `/sitemap.xml` and the `Sitemap:` lines of `robots.txt`.
- `harvest`: discovery reads the `Dom` (the rendered one when there was a render) before `extract`.
- `cli.py`: the `crawl` subcommand and ticket 19's options.

## Answer

Resolved on 2026-12-20, test-first in slices, one commit each, on the branch `crawl-discovery` (worktree `../webharvest-31`, rebased on `main` after ticket 10's license): `feat(url)` normalise → `feat(discover)` → `feat(crawl)` `CrawlScope` and `Frontier` → `refactor(harvest)` subpackage → `feat(harvest)` discovery and sitemaps → `feat(cli)` `crawl` and help → `feat(skill)`. Each code commit passed `format.sh`, `lint.sh` and `test.sh` (coverage of `src/webharvest` stays 100 %, gate 96 %); the `network` tier was not run. 19's twelve decisions are the scope; where the code needed a choice 19 did not make, it is listed below.

### What was built

- `url.normalise` (19, decision 2): fragment dropped, scheme and host lower-cased (not the user information), default port dropped, empty path `/`, `%xx` upper-cased in path and query; query, trailing slash and index files kept.
- `discover.py`: `links(dom)` gives the `<iframe src>`/`<frame src>` first, then the `<a href>`, in document order, resolved with `url.resolve` against `dom.base_url` (whitespace around the value stripped; only `http`/`https`; unparsable values dropped); `sitemap_urls(body)` reads a `<urlset>` or `<sitemapindex>`, namespace optional, with the stdlib's `xml.etree` (lxml's parsers stay `dom.py`'s; Python 3.14's expat 2.6.3 refuses entity expansion attacks and an external entity is an error, tested).
- `crawl.py`: `Crawl(prefix, max_pages=40)`; `CrawlScope.of(url)` (decision 1), `contains` by whole segments on normalised URLs, scheme ignored, `may_list` for index children; `Frontier(requested, crawl=None)`: without a crawl it is `page`'s frontier, unchanged; with one it normalises the seed, sets the scope from the first record (the seed's final URL, or its own URL without a response) unless `--prefix` did, queues what `visited(record, fetched=…, found=…)` reports and what `discovered()` is given, rewrites `http://` on the scope's host to `https://` under an https seed, de-duplicates on the URL without its scheme, adds every record's final URL to the seen set, drops page resources and yields documents with `unsupported_content_type` `<type> by its extension, not fetched` (decision 7, `mimetypes.MimeTypes().guess_file_type` on the path, so a query does not hide `.pdf`), yields the rest with `max_pages_reached` `N pages fetched (--max-pages N)` once `max_pages` were fetched, and answers `duplicate_of` (decision 3; never for a requested URL). New code `duplicate` in `diagnostics.py`.
- `harvest.py` (384 lines) became the subpackage `harvest/` before discovery took it past 400 (`python-code-guidelines.md`): `request.py` (`HarvestRequest.crawl`, validated: one seed, a valid `--prefix`, `max_pages` ≥ 1, `command`), `run.py` (the seam and its loop), `live.py` (a page from its site; `Visit(record, fetched, found)`), `archive.py` (Wayback, which never discovers), `content.py` (what both make of a response) and `sitemaps.py`; `tests/harvest/` split the same way, `tests/harvest/helpers.py` for what they share; `lint.sh`'s module map reads subpackages; `architecture.md`, `testing.md` and the guidelines follow.
- Discovery in `harvest/live.py`'s `_extracted`, from the `Dom` about to be extracted (the render's after a render, the static one when the render is unusable under `auto`), before the pre-pass; the text branch returns nothing (a leaf); `_harvest_page` keeps the live visit's discoveries when the record comes from a capture, so nothing is discovered from a capture by construction. A discovered URL whose static fetch ends at a harvested page's final URL is `skipped` `duplicate`, after the fetch and before the gate.
- `harvest/sitemaps.py`, after the seed's record is written: `/sitemap.xml` of the scope's host on the seed's scheme, then `Robots.sitemaps` (the `Sitemap:` lines, new), each through the `PoliteFetcher`, checked with `Robots.allows` and its `Crawl-delay`; index children only when `CrawlScope.may_list`; a sitemap that cannot be read (invalid URL, disallowed, no response, challenge, status ≥ 400, not a sitemap) is an `info` log; `MAX_SITEMAPS = 20` per crawl.
- `cli.py`: `crawl URL` with `page`'s options (now one parent parser) plus `--prefix URL` and `--max-pages N`, no `WEBHARVEST_*` variable; `crawl --help` with the scope in three lines and `max_pages_reached`; `help output` gains `command`, the normalised `url` and `origin`'s four values; `help diagnostics` gains `max_pages_reached`, `duplicate` and the by-extension detail. `crawl --help` is 73 lines at 80 columns: **its cap is 80, approved by the human on 2026-12-20** over 19's pre-approved 60 (asked when the measured text did not fit; `page`'s layout kept). `webharvest --help` is 30 lines with the `crawl` line: its cap stays 30.
- Skill: when to crawl rather than `page`, the seed and `--prefix`, `--max-pages` and its time, `--render always` for navigation JavaScript builds, what makes a crawl exit 3, `origin`; the table's `max_pages_reached` row carries 19's criterion (a few pages → `page`, the tree → a larger `--max-pages`, ask the human before many more pages or minutes) and `duplicate` says there is nothing to do. The two rows landed with the CLI commit, because `TestSkill` requires the skill and `help diagnostics` to agree.

### Choices 19 left open

- The seed is discovered from even when it lies outside `--prefix` (its links are filtered by the scope like any other); "every HTML page in scope" read as "every page visited".
- "Has an extension" is `PurePosixPath(last_segment).suffix`: `/docs/v1.2` scopes `/docs/`.
- Not counted towards `--max-pages`: a page whose `robots.txt` could not be read (it is failed without a fetch), besides 19's list.
- `duplicate` is decided on the static fetch's final URL; a render's final URL joins the seen set through the record but is not checked for `duplicate`. A page harvested from a capture counts as harvested at its live final URL.
- A discovered URL httpx refuses (`fetch.url_problem`: control characters, over-long) is dropped, never fetched: an invalid URL inside a fetch would be an internal error.
- Sitemaps are checked against `robots.txt` and capped at 20; gzipped and plain-text sitemaps are not read (they fail as "not XML", logged).

### Corpus check (live, 2026-12-20)

Commands run from the worktree, output in the session's scratchpad, each manifest compared with the case's `expect.discovery` by a throwaway script (`min_pages` against harvested records; `must_include` against harvested `url`/`final_url`; `must_exclude` against every record):

| Case | Command | Records | Harvested (origin) | `min_pages` | `must_include` | `must_exclude` | Exit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `devart-docs-discovery` | `crawl …/schema-compare-for-sql-server/ --render never --max-pages 200` | 171 | 169 (1 requested, 6 link, 162 sitemap) | 60 ✓ | 3/3 | — | 3 |
| `xsql-helpstudio-iframe` | `crawl …/webframe.html --render never --max-pages 120` | 91 | 90 (4 iframe, 86 link) | 80 ✓ | 2/2 | — | 3 |
| `pgmig-discovery` | `crawl https://pgmig.readthedocs.io/` | 4 | 4 (1 requested, 3 link) | 4 ✓ | 3/3 | 1/1 | 0 |
| `apgdiff-site-discovery` | `crawl https://www.apgdiff.com/` | 24 | 19 (1 requested, 16 link, 2 sitemap) | 15 ✓ | 3/3 | 3/3 | 0 |
| `redgate-sdc-docs-discovery` | `crawl https://documentation.red-gate.com/sdc` | 65 | 40 (1 requested, 39 link), 25 `max_pages_reached` | 30 ✓ | 1/3 (1 more skipped at the cap) | — | 0 |
| same | `… --max-pages 150` | 70 | 70 (link) | 30 ✓ | 3/3 | — | 0 |
| same | `… --render always --max-pages 80` | 92 | 80 rendered, 12 `max_pages_reached` | 30 ✓ | 2/3 (1 more skipped at the cap) | — | 0 |

What it confirms and what it corrects in 19's "Corpus check":

- **Devart** is reached through its sitemap without a render: of the index's 47 children, `may_list` keeps 2, the product's `sitemap.xml` and the root's `static_sitemap.xml` (checked by running `sitemap_urls` and `may_list` on the live index); exit 3 comes from two sample-report pages that give `no_content` without a render.
- **xSQL** is reached through its iframes (`webframe.html` → `webnav.html`, `webtoc.html`, `webindex.html` → 86 pages). The seed itself, a frame page, fails `no_content` (as the case's notes expect), so a crawl whose tree is complete exits 3: the skill says so; fog below.
- **pgmig and apgdiff** statically, as expected. pgmig's `/configuration/` is never recorded (out of scope). apgdiff's `/index.php` now redirects to `/` and is `skipped` `duplicate` (19 had it as the same content without a redirect); its four `.zip` downloads are recorded unfetched, its image and stylesheet dropped.
- **Redgate is reached without a render**, against 19's "only with `--render always`": 19 counted the seed's static links (3), but each page's static HTML links its part of the tree, so BFS reaches all three `must_include` pages and 70 pages with `--max-pages 150`. The rendered crawl finds more: 92 URLs at its cap, of which 18 harvested pages the static crawl never saw (the whole `/sdc/getting-more-from-sql-data-compare` section). The skill therefore advises `--render always` for the whole tree of a site whose navigation JavaScript builds, with Red Gate as the example, and not only when a crawl brings few pages.

### Not done here

- Bench: `WebharvestSubject` and the corpus' `discovery` scoring stay [33](33-webharvest-bench-subject.md)'s (Comment there).
- No ADR: every choice is reversible. No `BREAKING CHANGE:` footer (19: no version published).

### Code review (2026-12-20, `/code-review` against `826abbe`, two axes)

Fixed as the human asked. Each fix went into the commit that introduced the code; the old head is tagged `backup/review-31-before-fixes`.

- **Standards, documented rules:**
  - The skill no longer copies `--max-pages`' default or the interval between one host's requests. Nor does it state the exit-code rule: it says a failed discovered URL counts and points to `crawl --help`.
  - The render is decided by `content.DEFAULT_EXTRACTOR`'s main content (`content.render_due`), not `extract.DEFAULT_EXTRACTOR`'s. Replacing the extractor as `testing.md` says now replaces both, tested.
- **Standards, smells:**
  - `page` keeps `Frontier`, and a crawl gets `CrawlFrontier(seed, crawl, sitemaps=…)`, which extends it: no more `crawl is None` checks.
  - The crawl frontier reads the sitemaps itself once the seed is visited, through the `sitemap_pages` that `harvest` builds it with. `run.py` no longer decides when, nor reaches through `Harvest`.
  - Pages and sitemaps share `harvest/access.fetch_allowed`, which raises `DisallowedError` or `RobotsUnreadError`.
  - `CrawlScope._path_on_host` holds the host check that `contains` and `may_list` both repeated.
  - `find` moved to `diagnostics.py`.
  - Renamed: `_full`/`_cap` → `_max_pages_reached`/`_skipped_at_max_pages`; `_PAGE_OUTPUT`/`_PAGE_TOPICS` → `_HARVEST_OUTPUT`/`_HARVEST_TOPICS`.
  - `crawl`'s positional is `urls` with `nargs=1`, so `cli.py` switches on the command once. Help text unchanged.
- **Spec:**
  - The skill's threshold (19, decision 6): ask the human before a `--max-pages` above 200, the human's choice over a time estimate.
  - `help output` lists "an empty path as /" among the normalisations.
  - Sitemap children are de-duplicated on normalised URLs.
- **Found while writing a test:** `fetch.url_problem` accepted URLs that `urlsplit` refuses, such as `https://[example.com/`, and `robots.py` then raised inside the harvest. `page` with such a URL ended in an internal error before this ticket (checked by running `826abbe`'s code); in a crawl, so would a malformed `Sitemap:` line. Fixed in a commit of its own, `fix(fetch)`, before discovery, with the human's approval.

Decided with the human:

- Kept:
  - The `crawl --help` cap of 80, confirmed.
  - The skill's wider `--render always` advice, approved and recorded in 19's Comments.
  - Sitemaps are still read when the seed alone reached `--max-pages`: their URLs, skipped, tell the agent how large the tree is.
- Left for later: `cli.py` at 405 lines, past the guidelines' ~400; and the `harvest/__init__.py` docstring, whose list of modules lacks `sitemaps` and now `access`.

Kept by the agent:

- The `Harvest` instance named `run`: `CONTEXT.md` defines a harvest as one run.
- `CrawlScope.host` includes any user information.
- `duplicate` is checked on the static fetch's final URL only (Choices above).
- ADR 0001 is not amended for `harvest/` being the first subpackage, since ADRs are dated records.
- `crawl --help`'s scope takes three lines, not 19's two, within the approved cap.

## Comments

**2026-12-16, from [ticket 25](25-port-prepass.md).** Resolve discovered links with `webharvest.url.resolve(dom.base_url, href)`, not `urljoin`: `urljoin` drops empty path segments, which breaks Wayback-style paths that embed a URL. Discovery reads the `Dom` before `extract`, so its `href`s are still as the page wrote them; the pre-pass makes them absolute only afterwards.

**2026-12-17, from [ticket 38](38-skill-for-page.md).** Once 38 has written `skills/webharvest/SKILL.md`, this slice updates it in its own commit for what it adds (`webharvest crawl`: how to harvest a documentation tree, scope, discovered URLs and their diagnostics), as `AGENTS.md` requires when a change alters a documented fact. If this slice lands before 38, leave the skill to 38.

**2026-12-18, from [ticket 35](35-text-pages.md).** A discovered URL whose response is a text page (`gate.TEXT_MEDIA_TYPES`) is harvested like a requested one when it is in scope, and is a **leaf**: no link is discovered from Markdown or `llms.txt` ([34](34-plain-text-markdown.md), decision 7; Markdown link discovery is [36](36-markdown-alternates.md)'s). `harvest._extract` branches by media type before `parse`, so a text page has no `Dom`: discovery belongs on the HTML branch only. Test it with a discovered `text/plain` page that holds links: harvested, nothing queued from it.

**2026-12-18, from [Access options](20-access-options.md).** `--help` is getting a layout of its own in [Progressive disclosure for `--help`](42-help-progressive-disclosure.md); ideally settled before this slice adds `crawl`'s text, though it does not block it. Access values (deadline, retry, 1 s per host, `Crawl-delay` up to 10 s) come from [30](30-politeness-robots.md) with no `crawl`-specific knob.

**2026-12-18, from [Progressive disclosure for `--help`](42-help-progressive-disclosure.md).** Once [Help topics and a short `--help`](43-help-topics.md) lands, `--help` has two layers: a short `--help` per command, with a line cap measured at 80 columns, and `webharvest help <topic>` (`output`, `diagnostics`, `text-pages`). Land after it. This slice's flags and configuration rows go in its command's `--help`, raising the cap in the same commit with the human's approval (42, decision 6); what it adds for reading a result (new diagnostic codes, frontmatter fields) goes to `webharvest help diagnostics` or `webharvest help output`, a new topic only when the case asks for one (42, decision 2).

**2026-12-20, from [ticket 29](29-render-escalation.md).** The `Dom` to discover from is `harvest._Source.page` when it is a `Dom`: the rendered one after a render, the static one otherwise, untouched until `_extracted` runs the pipeline on it. A text page's `page` is its text (a leaf). `_html_source` already parses both, so discovery goes between it and `_extracted`.

**2026-12-20, from [Wayback](32-wayback.md).** `harvest._harvest_page` looks a page up in the Wayback Machine once its live record is done (`_live_page`, then `_archived_page` when `_falls_back`). Discover only from the live page's `Dom`, inside `_live_page`'s flow: the capture's `Dom` never leaves `_archived_page`, which keeps 04's "discovery never follows links from captures" by construction; do not move discovery after the Wayback step. A discovered URL that `robots.txt` forbids and that has no capture ends `failed` with `wayback_unavailable` under `--wayback`, so it changes the exit code to 3 (04's rule for discovered failures); say so in `crawl --help` or the skill. `harvest.py` is 363 lines: discovery will take it past the subpackage trigger of `python-code-guidelines.md`. `PoliteFetcher` now takes a `Clock` and `turn_of`.

**2026-12-20, from [Crawl scope, order and discovery options](19-crawl-scope.md).** The values are 19's Answer, decisions 1–12; in short, for this slice:

- `CrawlScope`: the host of the seed's **final** URL; path = its directory when the last segment has an extension, else the path itself as a directory (`/sdc` covers `/sdc` and `/sdc/…`, never `/sdc16`); whole segments; the scheme does not count. `--prefix URL` replaces it under the same rules; the seed is harvested even outside it; an invalid `--prefix` exits 2 before any request.
- Normalisation (in `url.py` or `crawl.py`, before de-duplication and the scope check): drop the fragment, lower-case scheme and host, drop the default port, empty path → `/`, `%xx` upper case; keep the query and the trailing slash; under an https seed rewrite an `http://` URL on the scope's host to `https://` before fetching. The manifest's `url` is the normalised URL.
- Every page's normalised `final_url` joins the seen set; a **discovered** URL whose `final_url` was already harvested → `skipped`, new code **`duplicate`** (detail `same final URL as <url>`), no file. `page` unchanged. Add it to `diagnostics.py`, `help diagnostics` and the skill's table (`TestSkill`).
- Sources, no flag: `<a href>` → `link`; `<iframe src>`/`<frame src>` → `iframe`, queued before the page's links; sitemaps from `/sitemap.xml` and `Robots`' `Sitemap:` lines, read **after** the seed (the scope needs its final URL); an index's child is fetched only when its directory contains the scope or lies within it; sitemaps never enter the manifest (failure = `info` log). Discover from every HTML page in scope, from the `Dom` that is extracted; no render for discovery.
- Order: one FIFO (BFS): seed, its iframes, its links, the sitemap's URLs in scope, then each page's discoveries.
- `--max-pages N`, default 40: counts URLs fetched as pages (any outcome); not `robots_disallowed`, sitemaps, `robots.txt`, images, Wayback attempts or URLs skipped by extension. The rest of the queue → `max_pages_reached`.
- By `mimetypes.MimeTypes()` on the URL (as `image_files.py`): fetch `None`, `media_type.py`'s processed types and `application/x-httpd-php`; drop silently `image/*`, `font/*`, `text/css`, `text/javascript`, `application/wasm`; record the rest unfetched as `skipped` `unsupported_content_type`, detail `<type> by its extension, not fetched`.
- A URL in scope that redirects out of it is harvested; its links are filtered by the seed's scope. Out-of-scope URLs are not recorded.
- Help: `crawl --help` with `--prefix`, `--max-pages`, two lines on the scope, one on `max_pages_reached`; no `WEBHARVEST_*` for either. Caps pre-approved by the human: `crawl --help` = measured length rounded up to the next ten, at most 60; `webharvest --help` 30 → 40 only if the `crawl` line needs it; beyond that, stop and ask. No `BREAKING CHANGE:` footer (no version published yet, the human).
- Skill: how to crawl a tree; on `max_pages_reached`, read the skipped URLs and decide by the task (`page` for a few, a larger `crawl` for the tree, ask the human before many more pages or minutes); repeat a JS-navigated site with `--render always` when the crawl brings few pages (Redgate).
- Corpus check: with `--max-pages` large enough, Devart is reached through its sitemap (169 URLs) even without a render, xSQL through its iframes, pgmig and apgdiff statically; Redgate only with `--render always`.
