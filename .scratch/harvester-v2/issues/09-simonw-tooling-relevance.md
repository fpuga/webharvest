# Relevance of Simon Willison's tooling (shot-scraper, showboat/chartroom, files-to-prompt)

Type: research
Status: resolved
Blocked by: —
Label: wayfinder:research

## Question

Do any of these tools contribute something to webharvest — as a component, as an alternative to a planned piece (headless escalation, DOM pre-pass, benchmark runner/report), or at the architecture/design level (CLI shape, plugin seams, output for LLM consumption, reproducible "showing your work" artefacts)? Sources to start from (suggested by the human):

- https://simonwillison.net/2026/Feb/17/chartroom-and-datasette-showboat/
- https://simonwillison.net/2022/Mar/14/scraping-web-pages-shot-scraper/
- https://github.com/simonw/files-to-prompt

Verify against primary sources (repos, code, CLI help, release history) — not blog claims. For each: what it is, maintenance status, concrete reusable ideas for specific webharvest tickets (link them), and an explicit adopt / borrow-idea / ignore verdict.

## Findings

- None of these tools should become a webharvest component. **shot-scraper**: borrow ideas; it can optionally serve as a zero-code headless config in the benchmark. **showboat**: borrow the verifiable-report idea. **chartroom**, **files-to-prompt**, strip-tags, rodney and the `llm` fragment plugins: ignore as components, with small borrowed ideas.
- **Top idea 1:** snapshot JS-rendered corpus cases as HAR and replay them offline with Playwright `route_from_har`. This was verified: an XHR-loaded page still rendered with its origin server down. It feeds 03 and 05.
- **Top idea 2:** map Playwright `net::ERR_*` errors and main-document statuses to explicit diagnostics. shot-scraper saves 404 bodies with exit 0 and turns DNS errors into tracebacks (verified). This feeds 04 and 06.
- **Top idea 3:** a showboat-style results document with an offline `bench verify` that diffs deterministic output only, keeping runtimes out of the verified part. This feeds 05.
- Smaller ideas: `aria_snapshot()` and JS count probes as loss-detector oracles; cog-generated `--help` in the README; fence escalation; never read stdin implicitly.

Details: [../research/09-simonw-tooling-relevance.md](../research/09-simonw-tooling-relevance.md)

## Answer

No tool becomes a webharvest component. Verdicts: **shot-scraper** → borrow ideas (optional no-code headless row in the benchmark; no supported Python API, uneven subcommands); **showboat** → borrow the "re-runnable results document + `verify`" idea (its byte-exact verify can't handle timings); **chartroom**, **files-to-prompt**, **strip-tags**, **rodney**, **datasette-showboat**, **llm-fragments-reader** → ignore as components. Ideas propagated: (1) record JS-rendered corpus pages as **HAR** and replay offline with Playwright `route_from_har` (verified locally) → [Build the benchmark corpus](03-build-corpus.md), [Run the extractor benchmark](05-run-benchmark.md); (2) own **error-to-diagnostic mapping for headless navigation** (`net::ERR_*`, empty-body 404 raising instead of returning, `HeadlessChrome` UA) + report which wait condition ended a render → [Output contract](04-output-contract.md), [Choose the extraction strategy](06-extraction-strategy.md); (3) **benchmark results doc generated from JSON + `bench verify`** offline re-run, runtimes outside the verified part → ticket 05. Also: accessibility snapshot / JS structural-count probe as loss-detector references; pre-pass must **unhide** `[hidden]` tab panels rather than drop them; open question on injecting a pinned Readability.js under strict CSP.
