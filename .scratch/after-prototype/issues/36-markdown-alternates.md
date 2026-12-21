# Markdown alternates

Type: grilling
Status: open
Blocked by: —
Label: wayfinder:grilling

> Moved on 2026-12-21 from [harvester-v2](../../harvester-v2/map.md) to [after-prototype](../map.md), by the human's split of that map. It keeps its number; links to other tickets point to harvester-v2 unless they moved too. Its blockers there (35) are resolved.

## Question

> Opened on 2026-12-16 by the human, from [Plain-text and Markdown responses](../../harvester-v2/issues/34-plain-text-markdown.md) (Answer, decisions 7 and 10): when a site offers its own Markdown version of a page (`llms.txt`, a `.md` twin, "copy as Markdown", as Claude Code's documentation does), webharvest should give that path more weight.

Should `harvest` prefer the Markdown alternate a site advertises over extracting its HTML, and should `crawl` discover pages from `llms.txt` and other Markdown?

Read first: `.scratch/harvester-v2/map.md`; the Answer of [34](../../harvester-v2/issues/34-plain-text-markdown.md) ("Facts checked", decisions 6, 7 and 9); [ADR 0001](../../../docs/adr/0001-package-seams.md) ("Per page, in `harvest`", discovery reads the `Dom`); [Output contract](../../harvester-v2/issues/04-output-contract.md) (`origin`, frontmatter, diagnostics); [Crawl scope, order and discovery options](../../harvester-v2/issues/19-crawl-scope.md) and [Crawl and discovery](../../harvester-v2/issues/31-crawl-discovery.md).

Facts from 34 (2026-12-16, one GET each): `code.claude.com/docs`, `platform.claude.com/docs` and `vercel.com/docs` advertise `<link rel="alternate" type="text/markdown">`, serve `URL.md` and answer `Accept: text/markdown` with Markdown; `docs.astral.sh/uv` only links `…/index.md` from its `llms.txt`. `HttpxFetcher` sends a browser `Accept`. Claude's Markdown carries MDX components (`<HomePage>`).

Questions to settle:

1. **Which mechanisms:** `<link rel=alternate type=text/markdown>` (free: the `Dom` is already parsed), the `URL.md` twin (a guess, an extra request, 404s), `Accept: text/markdown` negotiation (changes every request's headers), `llms.txt` at the site root.
2. **When:** always in `page` and `crawl`, only in `crawl`, or behind a flag; and whether the HTML is still fetched first (gate, robots, challenge on the real page).
3. **Fidelity:** is the site's Markdown the same content as its HTML? MDX components, missing sections, stale twins. Does the bench measure alternates against the HTML extraction before trusting them?
4. **Reporting:** `extractor` (`passthrough(text/markdown)`), `url` vs `final_url` vs the alternate's URL, a new diagnostic or not, `origin`.
5. **Crawl:** discovering links in text pages (`[text](url)`, autolinks; regex or markdown-it-py), `llms.txt` as a sitemap-like source, how it meets 19's scope (Vercel's `/docs/llms.txt` redirects to `/llms.txt`), de-duplicating a page and its twin.
6. **Contract and slice:** flags or none (06 §10, no knobs), `--help`, and where it lands (31, a slice of its own, or after v2).

Done when the Answer fixes the mechanisms, when they apply, how they are reported, and the slice that implements them (or rules it out of v2's scope with a revisit trigger), and the map's Decisions so far has a line for it.

## Comments

**2026-12-20, from [Crawl scope, order and discovery options](../../harvester-v2/issues/19-crawl-scope.md).** Where 19 touches this ticket: (1) URLs listed in an `llms.txt` would pass 19's crawl scope like any discovered URL; an `llms.txt` outside the scope (Vercel's `/docs/llms.txt` redirects to `/llms.txt`) would need a rule like 19's for sitemap index children (fetched when its directory contains the scope). (2) `origin` has no value for `llms.txt` (`requested | link | sitemap | iframe`): reuse `sitemap` or `link`, or a contract change. (3) 19's normalisation does not join a page and its `.md` twin, and `duplicate` catches only a shared `final_url`: twin de-duplication stays here. (4) By 19's decision 7, a discovered `.md`/`.txt` URL is fetched (a text page type) and is a leaf.

**2026-12-20, from [Crawl and discovery](../../harvester-v2/issues/31-crawl-discovery.md).** Where discovery now plugs in, for whatever this ticket decides about `llms.txt`: every discovered URL enters through `Frontier.discovered(DiscoveredUrl(url, origin))` (`crawl.py`), which normalises it, applies the crawl scope and the extension rule, and de-duplicates it. Pages discover only on the HTML branch, in `harvest/live.py`'s `_extracted` (`discover.links(dom)` before the pre-pass); the text branch returns no discovered URL, so a text page is a leaf by construction (tested in `tests/harvest/test_live.py`). Reading the links of an `llms.txt` would be a new pure function in `discover.py` over the text, called on that text branch when `frontier.crawling`. For an `llms.txt` outside the scope, `CrawlScope.may_list` is the rule 19 gave sitemap index children, reusable as is.
