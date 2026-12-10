# Landscape of HTML→Markdown extractors to benchmark

Type: research
Status: claimed
Blocked by: —
Label: wayfinder:research

## Question

Which HTML→Markdown / main-content extractors are worth benchmarking against trafilatura's failure patterns (dropped `<ul>`/`<li>`, tables with SVG/`<img alt>`/CSS-icon/`<td class="checked">` checkmarks, collapsed/trailing sections, inline `<img>` diagrams, code-block language hints, `\xa0`, JSON-LD `dateModified`/author, self-referential heading anchors, Next.js/Vue SSR markup)? Cover all families: (1) local libraries/CLIs in any language — e.g. trafilatura, markitdown, docling, pandoc, html2text, readability-lxml, `@mozilla/readability` + turndown, defuddle, Rust/Go crates; (2) headless rendering (Playwright, Chrome `--dump-dom`) feeding those extractors; (3) remote services as ceiling only (Jina Reader, Firecrawl…). For each: maintenance status (last release, activity), licence, install method on Linux, CLI availability, main-content vs. full-page conversion, table/list/image/metadata fidelity claims (verified from docs or source, not marketing), and known relevant open issues. Also note which are already installed locally (trafilatura 2.3.1, markitdown 0.1.9, docling 2.144.0, pandoc, html2text, node/npx, cargo, google-chrome). End with a recommended shortlist (≈6–10) for the benchmark.
