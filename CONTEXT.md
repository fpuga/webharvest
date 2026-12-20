# webharvest

Harvests web pages and documentation trees as faithful Markdown, and reports why a page could not be harvested, so LLM agents can trust what they read.

## Language

The glossary is seeded by the output contract ([ticket 04](.scratch/harvester-v2/issues/04-output-contract.md)). Each entry has a bold term, a definition and an `_Avoid_:` list of synonyms.

**Harvest**:
One run of `webharvest page` or `webharvest crawl`: the URLs it was given or discovered, and the output directory it fills with Markdown files and a manifest.
_Avoid_: scrape, crawl (for the whole run), job

**Page**:
One URL in a harvest and what was obtained from it: one outcome and, when it has content, one Markdown file.
_Avoid_: document, article

**Text page**:
A page whose response is plain text or Markdown, kept as it was served instead of extracted from HTML.
_Avoid_: raw page, passthrough (reserved for the `extractor` label), plain page

**Requested URL**:
A URL the agent named: an argument of `page`, or the seed of `crawl`.
_Avoid_: target

**Discovered URL**:
A URL a crawl found by itself, through a link, a sitemap or an iframe.
_Avoid_: target, subpage

**Crawl scope**:
The part of a site a crawl may visit: the URLs on the host of the seed's final URL whose path lies within the seed's directory, or within the prefix the agent gives. A discovered URL outside it is not visited and not part of the harvest; a page inside it is harvested wherever it redirects.
_Avoid_: prefix (the option that sets it), domain, boundary, site

**Manifest**:
The machine-readable record of every page in a harvest, and the source of truth for their outcomes and diagnostics.
_Avoid_: index, report

**Outcome**:
What happened to one URL in a harvest: `harvested` (content saved), `failed` (the site or the network prevented getting content) or `skipped` (webharvest chose not to process it).
_Avoid_: status (reserved for the HTTP status), result

**Diagnostic**:
A coded, documented fact about one URL that its consumer must know: why it failed or was skipped, or what may be missing from its content. Has a stable code and a free-text detail. Not a log message.
_Avoid_: error, warning, log

**Render**:
Loading a page in a headless browser and taking its DOM after its JavaScript has run.
_Avoid_: headless fetch, browser mode

**Escalation**:
Moving from a static fetch to a render because the static HTML lacks the page's content.
_Avoid_: fallback

**Escalation signal**:
A fact in the static DOM that suggests the page needs a render to show its content. Escalation happens when at least one fires.
_Avoid_: trigger, heuristic

**Capture**:
A copy of a URL the Wayback Machine archived at one moment. With `--wayback`, a page whose site gives no content is harvested from its latest capture, and keeps describing the live site besides.
_Avoid_: snapshot (reserved for the corpus), archived page, memento

**Main content**:
The part of a page that webharvest converts to Markdown: the region the page marks as its main one, or the whole page when it marks none or the marked region holds too little of its text.
_Avoid_: scope (reserved for crawl scope), boundary, article

**Metadata**:
What a page declares about itself in its markup: its title, author, publication and modification dates, and language. Read from that markup, never inferred from the page's prose.
_Avoid_: frontmatter (the YAML block that carries the metadata with other fields), page info, properties

**Loss**:
Content of the source that is missing from the Markdown of a page that has content.
_Avoid_: dropped content, extraction gap

**Loss check**:
One comparison of the main content with its Markdown, by which the Markdown may have lost content: the share of the main content's words it holds (text coverage), or how many of one structure's elements it writes (headings, list items, images, table rows, code blocks). A check fails when its value crosses its threshold; `suspected_loss` lists the failed checks.
_Avoid_: signal (reserved for escalation), indicator, heuristic
