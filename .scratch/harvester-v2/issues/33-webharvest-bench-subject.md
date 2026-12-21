# webharvest as a bench subject

Type: task (AFK)
Status: resolved
Blocked by: 27, 28, 29, 31
Label: wayfinder:task

## Question

Make webharvest itself a bench subject, so the corpus scores its diagnostics, escalation and discovery.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Run the extractor benchmark](05-run-benchmark.md); `corpus/README.md` (`diagnostic*` and `discovery` keys); `bench/README.md`.

Scope:

- `WebharvestSubject`: runs `harvest()` with `SnapshotFetcher` (`page.html` with the captured status and headers) and `SnapshotRenderer`, `--render auto`, a temporary `out_dir`; reads `manifest.json` and the `.md` into the bench's `Extraction` (`diagnostics`, `pages`, `url_diagnostics`).
- Decide how `SnapshotFetcher` serves the URLs of `discovery` cases that have no snapshot of their own.
- Where the loss detector is calibrated, add `diagnostics: [suspected_loss]` assertions to the corpus.
- Regenerate `bench/RESULTS.md`; `bench verify`.

## Comments

**2026-12-17, from [ticket 26](26-port-metadata.md).** C30 (`scope-markdownify+meta`) is now `ExtractorSubject(…, metadata=True)`: the pipeline's `Extraction.metadata`, not the frontmatter. Once `WebharvestSubject` reads the `.md`, it can score `metadata` from the frontmatter itself (what the agent reads), and C30 may then be redundant with it.

**2026-12-17, from [ticket 27](27-body-images.md).** Run `harvest` with `download_images=False` (the default): the corpus' `images` assertions expect absolute `src`s, which web images then keep, as `ExtractorSubject` keeps them with `KeepSources`. No static snapshot has a `data:` image in its main content (probe in 27's Answer), so saving them changes no score. The SDC case's `diagnostics: [image_evidence]` stays unscored until [ticket 39](39-image-evidence.md).

**2026-12-17, from [ticket 28](28-loss-detector.md).** An `ExtractorSubject` now records its pipeline's diagnostics as `reported` (`code: detail`) in `results.json`, never scored; `RESULTS.md` lists them under "Loss detector". `WebharvestSubject` reports scored `diagnostics` instead; keep `reported` unscored for the pipeline rows, or the `diagnostic*` keys of the gate cases turn into failures for them. No corpus page makes markdownify lose content (C26 and C28 report no `suspected_loss`), so a `diagnostics: [suspected_loss]` assertion needs a new case, for example one served through a converter that drops a `<form>`.

**2026-12-18, from the code review of [ticket 35](35-text-pages.md).** [40](40-text-page-corpus.md) is blocked by this ticket. It adds text-page cases that only `WebharvestSubject` can score, and an `ExtractorSubject` should report them as `n/a`.

**2026-12-20, from [ticket 29](29-render-escalation.md).** `SnapshotRenderer` exists in `bench/corpus.py`: `SnapshotRenderer(cases, root)` serves `rendered.html` with the `har` block of `meta.json` (`final_url`, `status`, `wait_condition` as `waited_for`), empty `headers` (the capture keeps none for the render), and `render_error` for a case without `rendered.html`. `load_page(…, "rendered")` already goes through it. The capture renders with `networkidle` alone, the CLI with network idle or 10 s after `load` (ADR 0002): the capture ended on network idle on all six HAR cases (`meta.json`), and the CLI's live renders of pgCompare pricing and Devart ordering did too (2026-12-20).

**2026-12-20, from [Wayback](32-wayback.md).** `HarvestRequest.wayback` defaults to `False`; leave it off in `WebharvestSubject`, whose snapshot `Fetcher` has no answer for archive.org's lookups. The corpus' two Wayback cases are explicit `id_` URLs, harvested as any page (`Wayback.capture` refuses archive.org's own URLs, so `--wayback` would change nothing for them). `PoliteFetcher` now takes `(inner, min_interval, clock, *, turn_of=host)`, with `polite.Clock`.

**2026-12-20, from [Crawl scope, order and discovery options](19-crawl-scope.md).** Two inputs for scoring `discovery` through `WebharvestSubject`: (1) remove `pgmig-discovery`'s `diagnostics_for: {https://pgmig.readthedocs.io/configuration/: http_error}`: that URL is outside the crawl scope (`/en/latest/`), so it is never fetched nor recorded (19, decisions 1 and 10); `must_exclude` keeps the regression. (2) Pass an explicit `max_pages` above the default 40 for cases whose `min_pages` exceed it (`devart-docs-discovery` 60, `xsql-helpstudio-iframe` 80); Redgate (`live_only`) needs `render="always"` besides.

**2026-12-20, from [Crawl and discovery](31-crawl-discovery.md).** What `WebharvestSubject` meets now:

- `crawl` is `HarvestRequest(urls=(seed,), …, crawl=Crawl(prefix=None, max_pages=N))` (`webharvest.crawl.Crawl`); the manifest's `run.command` is `crawl`, its `url`s are normalised (`url.normalise`) and its `origin`s are `requested`, `link`, `iframe` or `sitemap`. `harvest` moved into the subpackage `webharvest.harvest` (same imports); a variant extractor is monkeypatched at `webharvest.harvest.content.DEFAULT_EXTRACTOR`.
- After the seed, a crawl asks its fetcher for the scope host's `/robots.txt`, `/sitemap.xml`, the `Sitemap:` lines' URLs and the index children `CrawlScope.may_list` keeps: a snapshot fetcher must answer them or raise `FetchError` (an unread sitemap is only an `info` log). Every discovered page in scope is fetched up to `max_pages`, so a `discovery` case needs either snapshots of its discovered pages or a fetcher that answers them with something countable: deciding which is still this ticket's.
- The live reference, 2026-12-20 (31's Answer, "Corpus check"): Devart 169 harvested with `--max-pages 200` and `--render never`, 162 of them from the product's sitemap (its `must_include` come from it, so `max_pages` must reach past the seed's links); xSQL 90 with 120; pgmig 4 and apgdiff 19 with the default; Redgate 70 statically with 150 (all three `must_include`; 40 with the default gives 1 of 3), and 92 URLs with `render="always"` at 80.
- xSQL's seed, a frame page, is `failed` `no_content` while its frames and the tree are harvested: score `min_pages` on harvested records, not on the seed's outcome. apgdiff's `/index.php` is now `skipped` `duplicate` (it redirects to `/`).
- pgmig's `diagnostics_for: {…/configuration/: http_error}` still has to go (19's Comment): the URL is never recorded, as the live run confirmed.

## Answer

Resolved on 2026-12-21 (AFK). webharvest's whole flow is the bench's config **C33 `webharvest@replay`**: `harvest()` on each case's URL over the snapshots, scored on what an agent reads (`manifest.json` and the page's `.md`). The diagnostic and discovery keys are scored for the first time. No other config's score moved. Facts were checked by reading `bench/`, `src/webharvest/harvest/`, `robots.py`, `crawl.py`, `corpus/capture.py` and the snapshots' `meta.json`, and by the probes below. Nothing in `src/webharvest` changed.

### What was built

- `bench/model.py`: `Measured` (name, family, command, version), with `Subject` (`extract(page)`) and the new `HarvestSubject` (`harvest(case)`) under it. A `HarvestSubject` is given the case, not one input file, because a diagnostic case without a body (pgkit's DNS failure) and a crawl both need more than `page.html`. A new input kind, `replay`, names its configs (`webharvest@replay`). `runner.run_one` dispatches on the subject's type, and a `Config` refuses a `HarvestSubject` off `replay` or with `prepass`, and any other subject on `replay`. `corpus_fingerprint` fingerprints, for `replay`, the files of the extra URLs as `extra_urls`; `page.html` and `rendered.html` are already fingerprinted with their inputs.
- `bench/corpus.py`: `Case.live_only` and `Case.max_pages`; `check_replayable` (skips `live_only` and the conditional `connect_timeout` case, as `load_page` already did); `read_meta`, shared by every reader of `meta.json`; `extra_urls_sha256`.
- `bench/replay.py` (new): `SnapshotFetcher` (below), and `SnapshotRenderer`, moved from `bench/corpus.py`, which reads the corpus, while this module serves it to `harvest`.
- `bench/extractors/harvest.py`: `WebharvestSubject(cases, root)` runs `harvest(HarvestRequest(urls=(case.url,), out_dir=<temp dir>, render=AUTO, crawl=…))` with `SnapshotFetcher`, `SnapshotRenderer` and an `InstantClock` whose `sleep` only moves `monotonic` on. It uses `download_images=False` and `wayback=False` (27's and 32's Comments). A `discovery` case runs as `crawl` with `Crawl(max_pages=case.max_pages)`, any other case as `page`. `read_output` reads the first record (the requested URL's): its codes become `diagnostics`; its `.md` gives the body after the frontmatter, and the frontmatter's `author`/`date_published`/`date_modified` become `metadata` (26's Comment: what the agent reads), `None` without a file. A crawl adds `pages` (the final URL of each harvested record) and `url_diagnostics` (every record's URL and final URL with its codes). `pipeline.stages()` is factored out of `ExtractorSubject.command`, and C33's `command` reuses it.
- Scorer (`_discovery`): `min_pages` and `must_include` count harvested pages by final URL (31's Comment: score `min_pages` on harvested records, not on the seed's outcome). `must_exclude` now fails on **any** record of the crawl, whatever its outcome, not only on harvested pages: pgmig's regression was a URL that was fetched and failed (404), which a harvested-only check would let pass. Three tests were added, so each part of the rule has a passing and a failing test.
- Manifest: `max_pages: 200` on `devart-docs-discovery` and `120` on `xsql-helpstudio-iframe`, the values of 31's live reference; pgmig's `diagnostics_for` removed (19's Comment); Devart's product sitemap added to its `extra_urls` and the case recaptured on 2026-12-21, with the human's approval (below). `corpus/README.md` documents `max_pages` and the discovery rule; `bench/README.md` documents C33, `SnapshotFetcher`'s answers and the bench-only `render_error`; `architecture.md` lists `SnapshotFetcher` among the `Fetcher` adapters; `testing.md` says why `SnapshotFetcher` and `WebharvestSubject` have tests.
- Tests: `tests/test_bench_replay.py` (`SnapshotFetcher`'s answers), `tests/test_bench_corpus.py` (`check_replayable`, `extra_urls_sha256`), `tests/test_bench_harvest.py` (body, frontmatter metadata, a challenge, a crawl with placeholders and `max_pages`), `tests/test_bench_runner.py` (dispatch, the configs a `HarvestSubject` refuses, live-only skip) and `tests/test_bench_scoring.py`.

### How `SnapshotFetcher` answers (the decision left to this ticket)

1. **A URL any case captured**, as its page or an extra URL, requested or final (both normalised with `webharvest.url.normalise`), is answered as captured: final URL, status, saved headers, body, or the `FetchError` of the capture's `error_kind` (`dns_error` → `dns_error`, `connect_timeout` → `connect_timeout`, `timeout` → `read_timeout`, others → `connection_error`). One index covers the whole corpus, so a crawl that reaches another case's page (pgmig's three pages, apgdiff's links page, Devart's data-sources page) gets the real snapshot. A record the capture did not fetch (`robots_disallowed`) counts as not captured; none exists today.
2. **`robots.txt` and sitemaps (`.xml`) nobody captured: 404.** No capture keeps a `robots.txt`, and a 404 allows everything (RFC 9309, `robots.py`), which agrees with what the capture found: `robots_allowed` is true for 45 of 46 captured URLs (the 46th, pgkit, failed on DNS; checked on 2026-12-21, after Devart's recapture). A crawl therefore reads only the sitemaps captured as extra URLs (Devart's index and product sitemap, pgmig's, apgdiff's).
3. **Any other uncaptured URL, a page a crawl discovered: a placeholder text page** (`text/plain`, one line naming the URL, 200). It is harvested, never rendered and has no links: a text page is a leaf, and no escalation signal or loss check depends on its content.

Options weighed:

- A 404 or a `FetchError` for an uncaptured page: rejected. It would be indistinguishable from the real failures (pgmig's `/configuration/` is a captured 404), would give `min_pages` nothing to count, and would hide a crawl that wrongly fetches resources (apgdiff's `must_exclude`).
- A placeholder HTML page: rejected. Its text would have to stay above the escalation threshold (200 characters) and clear of the loss detector, which couples the bench to those values. A text page avoids both.
- Capturing every discovered page: rejected for now. That is hundreds of third-party pages and new network captures (the ticket's limit). It would measure deeper discovery (links of pages beyond the captured ones) and redirects of discovered pages. Trigger: a discovery regression that only such pages would show.

What follows from it, written in `bench/README.md`: a `discovery` case measures how far a crawl gets from the captured pages' own links and the captured sitemaps (scope, frames, filters, order, `max_pages`), one level past the captured pages. Redirects of uncaptured pages are not measured: apgdiff's `/index.php` is harvested offline (20 pages), while live it redirects to `/` and is a `duplicate` (19 pages, 31's reference).

### Other choices made here

- **`image_evidence` is scored and fails** on the SDC case (C33 0/1). 27's Comment said it "stays unscored until 39" when no subject scored diagnostics. Now that one does, the failure is the real gap that 39 is to close, as a `reproducible` case's failure should be. Making it `n/a` would need a list of the codes webharvest emits. Approved by the human in the code review (2026-12-21).
- **No `diagnostics: [suspected_loss]` assertion was added.** As 28's Comment found, no corpus page makes markdownify lose content, so C33 reports no `suspected_loss` anywhere. A positive case needs a new capture (or a page served through a converter that drops a `<form>`, which `harvest` cannot use without a monkeypatch). Left to [ticket 44](44-escalation-corpus.md), the human's choice in the code review (2026-12-21).
- **Redgate's discovery stays `live_only`.** 19's Comment asks for `render="always"`, but the replay cannot answer it: the seed's rendered DOM has 17 `/sdc` links, the tree comes from a lazy `/rest/scroll-viewport/…/tree/children` call that no snapshot answers (the case's `notes`), and the pages it discovers would be placeholders with no links, so `min_pages: 30` and the three `must_include` pages, two or three levels deep, cannot be reached. Scoring it would need captured renders of the tree's pages and a per-case render mode (44's Comment).
- **C33 records no `pipeline_diagnostics`.** Its `diagnostics` are scored. What it reported beyond the expected codes (for example `rendered` on pgCompare pricing) changes its Markdown hash when it changes, so `verify` still sees it.
- **C30 is now redundant with C33 for metadata**: both pass 5/5, 5/5 and 3/3 by field. It is kept: removing it would renumber C31–C33 (`bench/README.md`: a rebuilt config keeps its id). Proposed for the next renumbering.
- **Bench-only `render_error`.** A page whose escalation signals fire and that has no `rendered.html` keeps its static content with `render_error: no rendered.html captured …`, where the CLI would render it: the Devart docs seed and data-sources page (also a case of its own), and xSQL's frame page and navigation frame (probe of the code review, 2026-12-21). No assertion reads it. 44's HAR cases are the way to score those renders.

### Scores compared with the committed `RESULTS.md`

- **C1–C32: no score moved.** Their 23 records on `pgmig-discovery` lost the removed `diagnostics_for` assertion, which was `n/a` for all of them. No output hash changed, not even on Devart's recaptured seed, whose `page.html` changed bytes (fingerprint `0aef0d15…` → `619a87ef…`) but not what any extractor makes of it. The manifest hash changed.
- **C33 `webharvest@replay`** (new): all 144/151 (95 %), body only 131/138 (95 %), 32/37 cases passed (body), 0 errors. Two cases are skipped: `redgate-sdc-docs-discovery` (live only) and `diffypick-tcp-drop` (conditional, did not recur).
  - Content keys (`contains`, `not_contains`, `regex`, `images`, `links`, `code_blocks`, `rows`): 103/109, against C26's 101/109 on the same assertions. The +2 are pgCompare pricing (`Loading price` gone, `\d+/user/year` found): `auto` rendered it on a loading indicator, from its `rendered.html`. On the other 30 harvested pages that were not rendered, C33's body is byte-identical to C26's (equal `output_sha256`), so reading the `.md` back loses nothing.
  - Metadata: 13/13, as C30.
  - Diagnostic keys: `diagnostic` 6/6 (DNS, 404, Cloudflare, three AWS WAF), `no_content_from` 3/3 (C26 1/3: it extracts the 404 and challenge bodies), `diagnostics` 0/1 (`image_evidence`, above).
  - Discovery 19/19: pgmig 5/5 (4 pages, `/configuration/` never recorded), apgdiff 7/7 (20 pages, resources never recorded), xSQL 3/3 (90 pages with `max_pages` 120, as 31's live run; its seed fails `no_content`), Devart 4/4 (169 pages with `max_pages` 200, 162 of them from the product sitemap, as 31's live run).
  - The other failures are known limits: pgCompare product's mega-menu entry and apgdiff's donation line (boilerplate accepted by 06), Devart ordering (no generic signal, needs `--render always`: 29), Percona's Crayon code (06's known limit).

**Devart's discovery failed at first because of the corpus, not the crawl** (1/4, 10 pages). Its captured `sitemap.xml` is a sitemap index, and the product's own sitemap (`https://docs.devart.com/schema-compare-for-sql-server/sitemap.xml`), which lists the pages `must_include` names, had never been captured. The crawl asked for it (`may_list` keeps it) and got a 404 (`info` log: `not read: HTTP 404`). With the human's approval (2026-12-21), the URL was added to the case's `extra_urls`, and `uv run corpus/capture.py devart-docs-discovery --force` recaptured the case: the product sitemap answered 200 with 169 `<loc>`s, among them the three `must_include` URLs; the index was byte-identical, and the seed changed bytes only. Devart then passed 4/4, and C33 went from body 128/138 to 131/138.

### Probes

- `harvest` over every case with the bench's adapters, printing the requested record (scratch script, 2026-12-21): the outcome and diagnostics above. Every gate case fails with its code. Only pgCompare pricing is `rendered`, with `loading indicator <span role="status" aria-busy="true"> and 3 more; waited for networkidle`.
- The crawls compared with 31's live reference: pgmig 4 (live 4), xSQL 90 (live 90 with 120), apgdiff 20 (live 19, `/index.php` above), Devart 169, 162 from the sitemap and 2 `render_error` (live 169 with 200 and `--render never`; 10 before the recapture).
- C33 takes a median of 0.06 s per case and 0.37 s at most (Devart's crawl included), because the clock never sleeps.

Close-out: `./scripts/format.sh`, `./scripts/lint.sh` and `./scripts/test.sh` (1358 tests, coverage 100 %; 1364 after the code review) pass; `bench run` regenerated `RESULTS.md`; `bench verify` passes.

### Code review (2026-12-21, `/code-review` against `c38fdfa`, two axes)

No hard violation of a written standard; the Spec axis found the core scope implemented. Fixed, folded into the ticket's commits:

- Standards: `SnapshotFetcher` and `SnapshotRenderer` moved to `bench/replay.py` (`corpus.py` had become a reader and the replay's network); `read_meta` replaces three parsers of `meta.json`; `_check_condition` → `_skip_unrecurred_drop`; `SnapshotFetcher`'s docstring pointed to a `bench/README.md` section that does not exist; `read_output` uses `dataclasses.replace`; `_split` says why it reads YAML and not `split_frontmatter`'s lines; `testing.md` says why `WebharvestSubject` has tests; `bench/README.md`'s `render_error` list is dated and re-probed (it missed xSQL's navigation frame); a `Config` refuses a `HarvestSubject` with `prepass` or off `replay` (it would have reported `webharvest+pp@replay` without a pre-pass); `corpus_fingerprint` fingerprints the extra URLs' files, so `verify` sees a recaptured sitemap. `bench run` then moved no score: `results.json` gained the four `extra_urls` hashes, `RESULTS.md` is unchanged.
- Spec: the `robots_allowed` count, taken before Devart's recapture (now 45 of 46, in `bench/README.md` and above); why Redgate is not replayed (above); `image_evidence` kept scored and the `suspected_loss` case moved to 44, both the human's choices.
- Kept: `InstantClock` duplicates `tests/fakes.FakeClock`, but the bench does not import the tests and the package ships no fake; `run_one` keeps its one dispatch on `HarvestSubject` (`Config.measured`'s check is the type checker's). Not asked for and accepted as they are: `must_exclude` on any recorded URL (it keeps the pgmig regression that 19 asked for), the `Measured`/`HarvestSubject` protocols, `stages()` and `offline_configs(cases)`.
