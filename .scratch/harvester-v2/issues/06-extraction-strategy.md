# Choose the extraction strategy

Type: grilling
Status: open
Blocked by: 05, 15
Label: wayfinder:grilling

## Question

> Inputs from [Build the benchmark corpus](03-build-corpus.md):
>
> - Discovery must resolve relative links against the **final URL after redirects**. pgmig's "Zensical skips" were really 404s from `urljoin(seed_url, …)` after a 302 to `/en/latest/`, and its sitemap and canonical tags also point at 404s.
> - The JS-nav discovery cases are Scroll Viewport's lazy REST tree, Devart's inline `rawNavData` array (with a sitemap advertised in robots.txt) and HelpStudio's nested iframes.
> - Seen on the corpus but not yet scored: trafilatura 2.4.0 still fails on tick and matrix cells, div grids, link-only lists, trailing and collapsed sections, byline author and `dateModified`.

Given the benchmark results, what extraction strategy does v2 use? Options include: a single winning extractor; a cascade (A, then B if A fails); per-page multi-extractor runs with a loss detector (e.g. structural counts of `li`/`td`/`img`/headings in main content vs. Markdown) choosing or merging the best output; post-processing passes (JSON-LD metadata, `\xa0` normalisation, image placeholders, anchor rewriting); and when to escalate to headless rendering. Decide the default and the knobs exposed.
