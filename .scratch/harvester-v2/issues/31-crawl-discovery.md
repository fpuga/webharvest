# Crawl and discovery

Type: task (AFK)
Status: open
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
