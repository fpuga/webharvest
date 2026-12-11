# Run the extractor benchmark

Type: task (AFK)
Status: resolved
Blocked by: 02, 03
Label: wayfinder:task

## Question

> Inputs from [Build the benchmark corpus](03-build-corpus.md): read cases from `../../../corpus/manifest.yaml` and snapshots from `corpus/snapshots/<id>/` (rebuild with `uv run corpus/capture.py`, `--har` for HARs). Implement the matching rules and `expect` keys exactly as specified in `corpus/README.md`: plain matching, semantic `rows` yes/no markers, `images`/`links` URL resolution, `metadata`, `diagnostic(s)`, `discovery`. Cases marked `live_only` (Redgate SDC tree, Devart docs nav) need a live crawl. The diffy-pick TCP-drop case is conditional. `extra_urls` snapshots (frames, sitemaps, 404 targets) let the iframe, asset-filter and pgmig redirect-base discovery cases run offline at depth 1. Pass `--images` (or the equivalent) to trafilatura, since `harvest_web.py` did not and images are asserted.

> Inputs from [Landscape of HTML→Markdown extractors](02-extractor-landscape.md): use its 10-config shortlist; pin extractor versions inside the bench env (`uvx --from trafilatura==2.4.0`, `npx`, scratch-built crates) instead of upgrading the user's global `uv tool` installs; include a **rough DOM pre-pass prototype** so each local config is scored with and without it; Firecrawl ceiling only if the human creates an account and its ToS allow benchmarking — otherwise Jina Reader alone is the ceiling. Start from the synthetic smoke fixtures in `../research/assets/`.

Build a small benchmark runner in the repo (kept as a permanent dev tool, e.g. `bench/`) that runs each shortlisted extractor (from 02), with and without headless rendering where relevant, over every corpus case (from 03) using the cached snapshots, scores each assertion, and records runtime. Replay JS-rendered cases from their HARs (`route_from_har`) so the headless path is offline and reproducible. Generate the results document from results JSON and provide a `bench verify` that re-runs offline and diffs (showboat pattern; keep runtimes outside the verified part). Publish a results table (case × extractor, pass/fail per assertion, failure pattern tags) plus a per-pattern summary, linked from this ticket. Include the remote ceiling services on live URLs only for comparison.

## Plan

Agreed with the human on 2026-12-11. A permanent `bench/` dev tool (namespace package outside the wheel, `uv run python -m bench {run,report,verify}`), built in five slices, one commit each: (1) runner, scorer and trafilatura baseline; (2) the other local extractors; (3) the DOM pre-pass prototype, every local config with and without it; (4) the rendered input and the derived row; (5) the ceiling and this write-up.

Decisions taken with the human, which narrow the question above:

- **Q1 Ceilings: Jina Reader only.** No Firecrawl account. Jina is called keyless on the live URLs, throttled under 20 requests a minute, opt-in with `bench run --live`.
- **Q2 Headless input: the saved `rendered.html`.** No Playwright at bench time. HAR replay with `route_from_har` moves to the map's "Readability.js injection under strict CSP" item, where it is needed.
- **Q3 `diagnostic`, `diagnostics_for`, `discovery`: implemented and unit-tested in the scorer, `n/a` for extractors**, scored once `webharvest` is a bench subject. `no_content_from` is scored for every extractor. So this ticket does not crawl the `live_only` discovery cases.

## Answer

Done on 2026-12-11. Results: [`bench/RESULTS.md`](../../../bench/RESULTS.md), generated from `bench/results/*.json`. How to run and read it: [`bench/README.md`](../../../bench/README.md). `uv run python -m bench verify` re-runs the 22 offline configs (39 cases, about 35 s) and reproduces `results.json` byte for byte, which also showed every extractor to be deterministic. The numbers below are snapshots of that run; the table is the source.

**What was built.** `bench/` scores every config on every case from the snapshots. The scorer, `bench/scoring.py`, implements every `expect` key of `corpus/README.md` and is unit-tested. It will later score `webharvest` itself, which is when `diagnostic`, `diagnostics`, `diagnostics_for` and `discovery` stop being `n/a`. The configs are trafilatura 2.3.1 with `harvest_web.py`'s flags (the baseline) and trafilatura 2.3.1 with `--images` (attribution), plus rows 1–7 of the research 02 shortlist, each with and without a rough DOM pre-pass (`bench/prepass.py`). Three configs ran on the rendered DOM of the HAR cases. The derived body + metadata row is included. Jina Reader is the live ceiling (`--live`, `ceilings.json`).

**Scorer check.** The `harvest_web` row reproduces the manifest statuses: every scorable `reproducible` case fails, and the `not_reproducible` case and the `pg_dump` control pass. The one exception is `control-thebuild-retail-ddl`, which fails `date_modified`, the gap its notes already record. Scoring found two manifest errors, both fixed (see `corpus/README.md`, Inventory). Three scorer rules were sharpened along the way and documented in `corpus/README.md`: the label is the first cell with text; column names may sit in a row above the matched one; div-grid markers are read in column order.

**Findings** (body-only pass rate, so that configs without metadata compare like with like):

- **Today's `harvest_web.py` passes 38 %.** Adding `--images` alone gives 49 %: trafilatura 2.3.1 without `--images` drops Altova's collapsed "what's new" sections and alt-less tick images. trafilatura 2.4.0 gives 56 % and `--recall` 64 %.
- **Full-page converters on a selector scope beat the main-content extractors.**
  - Without the pre-pass: scope → htmd 80 %, markitdown 81 %, defuddle 71 %, mdream 71 %, Readability + turndown 57 %, readability-lxml → xberg 44 %.
  - Recall is what the corpus mostly measures: trailing and middle sections, link-only lists, comments, div grids and dropped tables. Heuristic boundaries lose those.
  - The boundary costs little on this corpus: one nav leak on Redgate pgCompare, and none of the scope configs harvested a challenge body except markitdown.
- **The pre-pass helps every extractor (+4 to +10 assertions) and breaks nothing.** scope → htmd + pre-pass and markitdown + pre-pass reach 88 %.
  - It fixes CSS-icon ticks (Redgate) for every extractor, lazy images (Altova) for htmd, `td.checked` cells (ApexSQL) for full-page converters, NBSP in `<pre>`, and Devart docs' `visibility: hidden` topic for Readability.
  - On the research 02 smoke fixture it restores all four checkmark cells for every extractor except trafilatura, which drops `<img alt="Yes" src="check.svg">` even with `--images`.
- **Rendered DOM.** On the six HAR cases, the rendered DOM lifts scope → htmd + pre-pass from 16/21 to 21/21; mdream gets 20/21 and defuddle 21/23. Only the rendered DOM has Redgate pgCompare's prices and Devart's edition cards (`js-rendered` 2/7 → 7/7). Every other assertion passes on some static config.
- **Assertions no static config passes:**
  - the two JS-rendered cases;
  - `date_modified` on both thebuild.com pages: `htmldate.find_date(original_date=False)` returns the published date there, so the derived row passes 8/9 `metadata-date-modified`;
  - Percona's Crayon code as a fenced block: every config renders the line-number table.
  - PlanetScale's byline author is found by defuddle only.
- **Derived row** (scope → htmd + pre-pass body, trafilatura metadata, htmldate modified date): 88 % of body assertions and 10 of 13 metadata assertions.
- **Jina Reader ceiling** (live, 2026-12-11): 76/125 against 99/112 for markitdown + pre-pass on the snapshots. It renders JS (pricing, ordering), but:
  - it rewrites every image alt to `Image N: …` and drops code-block languages;
  - it leaves out comments, CSS ticks and `pg_dump`'s opening;
  - it answers HTTP 403 for the Wayback `id_` URLs and 422 for `apgdiff.com` and the dead `pgkit.dev`.

  The local configs beat it on this corpus.
- **Runtime.** Times are indicative, with 8 extractions in parallel and process start-up included for subprocess tools (see `RESULTS.md`). htmd and the in-process Python libraries take tens of milliseconds a page, the Node tools (defuddle, Readability over jsdom) a second or more, and trafilatura 2.3.1 run through uv about 0.3 s.

**Inputs for the tickets this unblocks:**

- [Choose the extraction strategy](06-extraction-strategy.md): the measured candidate is a selector scope plus a full-page converter (htmd or markitdown), after a webharvest-owned pre-pass, with metadata from separate tools.
  - JSON-LD `dateModified` needs its own reader, because htmldate misses thebuild.com.
  - The byline author needs a fallback: defuddle finds it, trafilatura does not.
  - Escalate to the rendered DOM when SSR placeholders are present.
  - A 4xx/challenge status must gate extraction: full-page converters harvest the Idera 404 body.
- [Triage failures for upstream contribution](07-upstream-triage.md): the per-case tables give extractor × assertion with and without the pre-pass, which tells upstream failures from markup that no extractor reads (text-less ticks). Candidates seen:
  - trafilatura: drops `.svg` images in table cells; drops Devart's link-only list, the pg-diff trailing section and WordPress comments; still renders Crayon as tables; 2.3.1 loses tables with images when `--images` is off.
  - defuddle: misses div-grid rows and lazy images.
  - Readability and readability-lxml: drop the start of `pg_dump`.
  - xberg: drops images after readability-lxml.

**Left out, as agreed in the Plan:** HAR replay (moved to the map's strict-CSP item), Firecrawl, and crawling the `live_only` discovery cases.
