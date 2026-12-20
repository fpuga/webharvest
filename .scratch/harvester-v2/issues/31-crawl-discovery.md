# Crawl and discovery

Type: task (AFK)
Status: claimed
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
