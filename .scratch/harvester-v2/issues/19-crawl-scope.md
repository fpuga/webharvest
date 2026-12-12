# Crawl scope, order and discovery options

Type: grilling
Status: open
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
