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

## Comments

**2026-12-11, corrections after [ticket 15](15-regenerate-bench-results.md).** The results were regenerated after the scorer fixes ([13](13-fix-bench-scorer.md)) and the pre-pass and runner fixes ([14](14-harden-bench-prepass-runner.md)). The Answer above stays as written; this entry corrects it. The source is the new [`bench/RESULTS.md`](../../../bench/RESULTS.md), and every value below was read from it or from `bench/results/*.json`. No body assertion changed outcome in any of the 22 configs of this ticket. The 3 new `@rendered` configs without the pre-pass take codes C19–C21, so the former C19–C22 are now C22–C25.

- **"The pre-pass helps every extractor (+4 to +10 assertions)": wrong at this run already.**
  - Body-only (Totals): from +3 (defuddle, 80→83) to +13 (Readability + turndown, 64→77).
  - The "Pre-pass effect" table counts all assertions, metadata included, which gives +4 to +13. defuddle's extra +1 there is a `date_published`.
  - On the rendered DOM the pre-pass adds +3 for each of the three extractors.
  - "Breaks nothing" holds.
- **"Jina Reader ceiling: 76/125 against 99/112": the two sides had different bases.** 76/125 included Jina's 13 metadata assertions. Body-only, Jina passes **72/112 (64 %)**, against 99/112 (88 %) for `markitdown+pp@static`.
  - `RESULTS.md`'s per-case ceiling table had the same mismatch (e.g. bytebase 2/4 vs 1/1). `report.py` now compares body assertions only, on both sides.
  - The ceiling was re-scored offline from the cached Jina Markdown, after checking each file against the `output_sha256` it was scored with. The 13 metadata assertions are now `n/a`: 8 by ticket 13's rule (Jina reports no `author` and no `date_modified`), and the 5 `date_published` ones because the cache keeps only the body. 4 of those 5 passed in this run.
  - "The local configs beat it on this corpus" holds.
- **"The derived row passes 8/9 `metadata-date-modified`": that is the pattern bucket, not 8 of 9 `date_modified` assertions.** The bucket counts every assertion of the 2 cases tagged with that pattern, body and all metadata keys. Today it reads 8/9 for the derived row, and 7/7 for the trafilatura configs, whose `date_modified` is now `n/a`. `RESULTS.md` now has a "Metadata by field" section. Per field, the derived row passes:
  - `author` 4/5;
  - `date_published` 5/5;
  - `date_modified` **1/3** (Bytebase only). htmldate misses both thebuild.com pages.

  No other config produces `date_modified`.
- **"PlanetScale's byline author" does not belong under "Assertions no static config passes".** `defuddle@static` and `defuddle+pp@static` pass it, and so does defuddle on the rendered DOM, as the bullet itself says ("found by defuddle only"). Checked over every scored assertion in `results.json`, the assertions no static config passes are:
  - the two JS-rendered cases: Redgate pgCompare pricing's `\d+/user/year` and Devart ordering's three `contains`;
  - `date_modified` on both thebuild.com pages;
  - Percona's Crayon code block.

  Every other assertion passes on some static config, as the Answer says.
- **"`bench/scoring.py` implements every `expect` key of `corpus/README.md`": not true at this run.** The README did not document every rule the scorer applied (among them "column names in a row above", and the others ticket 13 lists). It is true after ticket 13.
- **The research 02 smoke-fixture claim holds.** Ticket 14 verified it with a probe. With the pre-pass, every extractor reads all four PostgreSQL cells as yes, except trafilatura and trafilatura-recall, which drop the `<img alt="Yes">` cell.
- **"Scorer check": `control-thebuild-retail-ddl` no longer fails `date_modified`.** trafilatura cannot produce that field, so it is `n/a` (ticket 13), and the control passes 5/5. The same applies to `bytebase-state-vs-migration-blog` and `thebuild-gucs-lock-timeout`: harvest_web now passes all their scored assertions. The scorer check reads them as "consistent: cannot produce metadata: date_modified" (rule agreed with the human in ticket 15), not as a mismatch. The incidents themselves are real.
- **Findings numbers, re-checked:**
  - Unchanged: 38 / 49 / 56 / 64 %; 80 / 81 / 71 / 71 / 57 / 44 %; 88 %; defuddle 71 %→74 %; mdream 20/21 and defuddle 21/23 on the rendered DOM; 10 of 13 metadata assertions for the derived row (4/5 + 5/5 + 1/3).
  - **16/21 → 21/21** still holds, but it adds up two gains. Without the pre-pass, the rendered DOM alone lifts scope → htmd from 13/21 to 18/21; the pre-pass adds +3 on either input.
  - **`js-rendered` 2/7 → 7/7** holds, and needs no pre-pass: `scope-htmd@rendered` already reaches 7/7.
- **Inputs for [ticket 06](06-extraction-strategy.md) are unchanged.** The static ranking and the measured candidate (a selector scope plus htmd or markitdown after the pre-pass, 88 %) are the same, so 06 gets no comment.
