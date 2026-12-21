# webharvest as a bench subject

Type: task (AFK)
Status: claimed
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
