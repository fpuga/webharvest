# Choose the extraction strategy

Type: grilling
Status: open
Blocked by: 05
Label: wayfinder:grilling

## Question

Given the benchmark results, what extraction strategy does v2 use? Options include: a single winning extractor; a cascade (A, then B if A fails); per-page multi-extractor runs with a loss detector (e.g. structural counts of `li`/`td`/`img`/headings in main content vs. Markdown) choosing or merging the best output; post-processing passes (JSON-LD metadata, `\xa0` normalisation, image placeholders, anchor rewriting); and when to escalate to headless rendering. Decide the default and the knobs exposed.
