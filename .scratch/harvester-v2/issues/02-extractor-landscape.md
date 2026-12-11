# Landscape of HTML→Markdown extractors to benchmark

Type: research
Status: resolved
Blocked by: —
Label: wayfinder:research

## Question

Which HTML→Markdown / main-content extractors are worth benchmarking against trafilatura's failure patterns (dropped `<ul>`/`<li>`, tables with SVG/`<img alt>`/CSS-icon/`<td class="checked">` checkmarks, collapsed/trailing sections, inline `<img>` diagrams, code-block language hints, `\xa0`, JSON-LD `dateModified`/author, self-referential heading anchors, Next.js/Vue SSR markup)? Cover all families: (1) local libraries/CLIs in any language — e.g. trafilatura, markitdown, docling, pandoc, html2text, readability-lxml, `@mozilla/readability` + turndown, defuddle, Rust/Go crates; (2) headless rendering (Playwright, Chrome `--dump-dom`) feeding those extractors; (3) remote services as ceiling only (Jina Reader, Firecrawl…). For each: maintenance status (last release, activity), licence, install method on Linux, CLI availability, main-content vs. full-page conversion, table/list/image/metadata fidelity claims (verified from docs or source, not marketing), and known relevant open issues. Also note which are already installed locally (trafilatura 2.3.1, markitdown 0.1.9, docling 2.144.0, pandoc, html2text, node/npx, cargo, google-chrome). End with a recommended shortlist (≈6–10) for the benchmark.

## Findings

- **No extractor keeps the CSS-icon or `td.checked` checkmarks, and most keep `\xa0` in `<pre>`.** webharvest needs its own DOM pre-pass before any extractor (icon/SVG `aria-label` to text, `<details>` unwrap, permalink strip, NBSP fix). The benchmark scores each config with and without it.
- **Benchmark trafilatura 2.4.0, not the local 2.3.1.** 2.4.0 adds code-language hints, strips permalink anchors and improves images. It still drops non-text table cells and has no `dateModified`; `htmldate(original_date=False)` fills that gap.
- **Main-content boundary and Markdown conversion are separate choices.** Defuddle is the strongest main-content contender. htmd, the Go html2markdown, xberg html-to-markdown and mdream are strong full-page converters. markitdown converts the whole `<body>`.
- **Shortlist of about 10 configs, with 2 remote ceilings:** Jina Reader (keyless, 20 RPM) and Firecrawl (1,000 credits a month).
- crawl4ai is excluded because it depends on stealth tooling. The local models (ReaderLM-v2 under CC-BY-NC, MinerU-HTML needing a GPU) are too heavy for the CLI.
- Full write-up: [../research/02-extractor-landscape.md](../research/02-extractor-landscape.md)

## Answer

Benchmark shortlist (10 configs; local ones scored with and without a DOM pre-pass): trafilatura **2.4.0** (± `--recall`; baseline — local 2.3.1 is outdated), defuddle 0.19.x, `@mozilla/readability`+jsdom+turndown(+gfm), readability-lxml → xberg `html-to-markdown`, selector scope (`main, article, [role=main]` else `body`) → `htmd` (≈4 ms, loss-detector superset candidate), mdream `--preset minimal`, markitdown 0.1.10 full page, Chrome `--headless --dump-dom` feeding the best two (Playwright only if needed); ceilings Jina Reader (keyless) and Firecrawl (account + ToS review required). Plus a synthetic "best body + trafilatura metadata + `htmldate.find_date(original_date=False)`" row; optional pandoc 3.14, Go `html2markdown`, docling.

Key findings: (1) **no extractor recovers text-less checkmarks** (CSS icon / `td.checked`) and most keep `\xa0` → webharvest needs its **own DOM pre-pass** (icons/SVG/aria → text, unwrap `<details>`, strip permalink anchors, normalise nbsp) and the benchmark scores _pre-pass + extractor_; (2) boundary detection (defuddle strongest) and HTML→MD conversion are **separate choices** — most strong 2025–26 converters are full-page; (3) trafilatura 2.4.0 fixes code-lang hints and ¶ anchors but still has one date field — `htmldate` recovers `dateModified`. Excluded: docling from the CLI (5.9 GB, ~7 s/page, drops image URLs), crawl4ai (bundles stealth/anti-detection deps, conflicts with the no-evasion rule). Synthetic smoke fixtures saved in [`../research/assets/`](../research/assets/) (seed for the minimal fixture set). Existing upstream issues listed for [Triage failures for upstream contribution](07-upstream-triage.md).
