# Run the extractor benchmark

Type: task (AFK)
Status: open
Blocked by: 02, 03
Label: wayfinder:task

## Question

> Inputs from [Build the benchmark corpus](03-build-corpus.md): read cases from `../../../corpus/manifest.yaml` and snapshots from `corpus/snapshots/<id>/` (rebuild with `uv run corpus/capture.py`, `--har` for HARs). Implement the matching rules and `expect` keys exactly as specified in `corpus/README.md`: plain matching, semantic `rows` yes/no markers, `images`/`links` URL resolution, `metadata`, `diagnostic(s)`, `discovery`. Cases marked `live_only` (Redgate SDC tree, Devart docs nav) need a live crawl. The diffy-pick TCP-drop case is conditional. `extra_urls` snapshots (frames, sitemaps, 404 targets) let the iframe, asset-filter and pgmig redirect-base discovery cases run offline at depth 1. Pass `--images` (or the equivalent) to trafilatura, since `harvest_web.py` did not and images are asserted.

> Inputs from [Landscape of HTML→Markdown extractors](02-extractor-landscape.md): use its 10-config shortlist; pin extractor versions inside the bench env (`uvx --from trafilatura==2.4.0`, `npx`, scratch-built crates) instead of upgrading the user's global `uv tool` installs; include a **rough DOM pre-pass prototype** so each local config is scored with and without it; Firecrawl ceiling only if the human creates an account and its ToS allow benchmarking — otherwise Jina Reader alone is the ceiling. Start from the synthetic smoke fixtures in `../research/assets/`.

Build a small benchmark runner in the repo (kept as a permanent dev tool, e.g. `bench/`) that runs each shortlisted extractor (from 02), with and without headless rendering where relevant, over every corpus case (from 03) using the cached snapshots, scores each assertion, and records runtime. Replay JS-rendered cases from their HARs (`route_from_har`) so the headless path is offline and reproducible. Generate the results document from results JSON and provide a `bench verify` that re-runs offline and diffs (showboat pattern; keep runtimes outside the verified part). Publish a results table (case × extractor, pass/fail per assertion, failure pattern tags) plus a per-pattern summary, linked from this ticket. Include the remote ceiling services on live URLs only for comparison.
