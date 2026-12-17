# Design the package seams

Type: grilling
Status: resolved
Blocked by: 04, 06
Label: wayfinder:grilling

## Question

With the output contract ([Output contract](04-output-contract.md)) and the extraction strategy ([Choose the extraction strategy](06-extraction-strategy.md)) decided, where do `webharvest`'s module boundaries and Protocol seams go? Use `/codebase-design`. Revisit the provisional flat module list from [Package scaffolding decisions](08-scaffolding-decisions.md) #2 (`fetch`, `discover`, `prepass`, `extract`, `diagnostics`, `render`, `harvest`) with authority to change it. Questions to settle include: are boundary detection and HTML→Markdown conversion separate swappable stages with their own Protocols; is headless rendering a `Fetcher` (returns a DOM) or an `Extractor`, and where does escalation live; what the deep `Harvest` module takes and returns (the CLI's single seam); where the extraction-loss detector sits (raw HTML vs. Markdown); how non-Python extractors are wrapped (subprocess adapters); what the fakes in `tests/fakes.py` look like. Output: a module/Protocol map that the implementation slices follow, recorded as an ADR in `docs/adr/`. Must be resolved before any implementation slice beyond [Scaffold the package](11-scaffold-package.md).

## Comments

**2026-12-13, inputs from [Choose the extraction strategy](06-extraction-strategy.md).** The stages and their order are decided there (§3); where their seams go is this ticket's.

- **Stages, in order:** status/challenge gate → escalation check on the static DOM (render replaces the DOM) → pre-pass (whole page) → main content (`CONTEXT.md`) → body images on the main-content DOM (`data:` decoding, `--download-images`) → converter (markdownify) → Markdown post-processing. Metadata is read in parallel from the original DOM, before the pre-pass. The loss detector compares the converter's input DOM with its Markdown.
- **Markdown post-processing slot:** empty in v2, but the human asked for an ordered slot so a later Markdown → Markdown transformation moves no seam.
- **One converter**, no cascade or arbitration; boundary detection (main content) and conversion stay separate stages.
- **Requirement:** the bench imports webharvest's stages (pre-pass, main content and its threshold, converter and its options, metadata reader) instead of copying them, so re-measuring with new library versions or pages is `bench run`, and webharvest itself becomes a bench subject. Stage configuration must be explicit enough for the bench to build it.
- **Threads:** the main-content stage, the metadata reader and the pre-pass all parse with lxml; see the map's note on per-thread dictionaries (ticket 17).

**2026-12-17, from [ticket 27](27-body-images.md)'s review.** Answer #11's `OutputDir` (`write_page`, `image_sink`) was built as `OutputDir.page_files(url) -> PageFiles` (`write`, `discard`) and `OutputDir(path, *, downloader)`. The human accepted the deviation on 2026-12-17; the code as it is is in `docs/contributors/architecture.md`.

## Answer

Resolved on 2026-12-16 in a grilling + domain-modeling session with the human, using `/codebase-design`. The decision is recorded in [ADR 0001](../../../docs/adr/0001-package-seams.md), which owns the module/Protocol map; this Answer keeps the decisions in the order they were taken and what each one rested on. Facts were checked by reading the code (`src/webharvest/`, `tests/fakes.py`, `bench/model.py`, `configs.py`, `runner.py`, `scope.py`, `prepass.py`, `metadata.py`, `extractors/python_libs.py`, `extractors/_subprocess.py`) and the Answers of 04, 06, 08, 11 and 17. Nothing was implemented.

1. **The CLI's seam.** `harvest(request: HarvestRequest, *, fetcher, renderer) -> HarvestReport`. `harvest` writes `DIR/` itself and rewrites `manifest.json` atomically after each page, so an interruption keeps what was done. The CLI only translates. The exit-code rule is `exit_code_for(records)`. No Protocol for the filesystem or the clock. Rejected: returning everything in memory (fat CLI, lost work on interrupt), or a generator (writing split across modules).
2. **A pure pipeline module.** `extract.py` with `Extractor` (frozen dataclass of stages) and `DEFAULT_EXTRACTOR`. `harvest` takes no extractor parameter (06 §10, no knobs), and the bench builds variants. The bench's `Extractor` Protocol becomes `Subject`.
3. **One parse per page.** The lxml tree flows between stages. Only the converter and the loss detector receive the main content serialised as `str`: markdownify needs bs4, and an external converter fits through stdin.
   - 3b. `parse` returns an anemic `Dom(root, base_url, had_doctype)`, not a bare `HtmlElement` (the base URL and the doctype rule travel with the tree) and not a rich wrapper (it fails the deletion test or becomes a god object). `extract` receives a `Dom`.
   - 3c. `parse` always returns a `Dom`. Input with no element gives an empty document instead of `None`: the empty-body page must reach `no_content` by the normal path anyway, and every caller loses a branch.
4. **Protocols.** Only `Converter` has one: it has several real adapters today. `MainContent` is a concrete dataclass (its variants are parameters), the pre-pass and post-processing are tuples of functions, and the metadata reader is a function.
   - 4b. The pre-pass and post-processing have the same shape (ordered tuples on `Extractor`, no `PrePass` wrapper) but different signatures, because the signature follows the data: `DomStep = Callable[[Dom], None]` mutates in place, `MarkdownStep = Callable[[str], str]` returns new text.
   - 4c. The names `DomStep` and `MarkdownStep` say what each step operates on; the field names already say where it sits. `PreStep`/`PostStep` were rejected.
5. **Loss detector.** A `LossDetector` field of `Extractor`, with its thresholds as fields so the calibration slice can sweep them from the bench. It compares the converter's input with the **final** Markdown, after post-processing. **This refines 06 §8** ("compares the converter's input with its Markdown"), approved by the human: it guards what the agent receives, and it changes nothing in v2 while post-processing is empty.
   - 5b. `check(html, markdown) -> tuple[Diagnostic, ...]`, empty when there is nothing to report. It also emits `no_content` (empty Markdown from main content with text), so the two near-identical checks live in one place. Every stage that reports returns a tuple, and `extract` concatenates. The dataclass carries a method because it is a configured stage, and its `repr` describes the config in the bench results.
6. **Body images.** The `ImageSink` Protocol is injected into `extract`: `localise(src, index) -> str` is total, and `ImageDownloadError` is aggregated into one `image_download_failed`. `DirectoryImageSink` (in `output.py`) owns the on-disk layout and the contract's policy (`data:` always, `http(s)` with `--download-images`), and downloads through the `Fetcher`. The bench uses `KeepSources`. Rejected: two-phase extraction, and the image stage in `harvest` (it breaks 06 §3's order).
7. **Render.** A port of its own, `Renderer.render(url) -> Rendered`, neither a `Fetcher` nor a pipeline stage. The decision to escalate is the pure function `escalation_signals(dom, main_content)`, orchestrated by `harvest`. The static fetch always goes first, also with `--render always`: one flow, and the gate, content type and robots are decided on the real HTTP response.
   - 7b. `EscalationSignal(kind: SignalKind, evidence: str)`: a closed `StrEnum`, plus the specifics 04 wants in the `rendered` detail (`#app`). No class per signal: the detectors are private functions. "Escalation signal" was added to `CONTEXT.md`.
8. **Access layer.** `fetch.py` holds `Fetcher`, `Response`, `FetchError` and `HttpxFetcher` (4xx/5xx are a `Response`; network failures raise). The gate is separate from the adapter, so the render and the bench replay reuse it: `gate.py`, `gate(response) -> tuple[Diagnostic, ...]`. Politeness is a wrapper: `PoliteFetcher(inner, min_interval, sleep, monotonic)`, which images and robots also go through, plus its own instance for archive.org. `Robots(fetcher)` and `Wayback(fetcher).capture(url) -> Capture`.
   - 8b. `Wayback`, not `WaybackFetcher`: it is a client of a `Fetcher`, not one. Naming convention recorded in the ADR: an adapter is `<what distinguishes it><Port>`, and nothing else takes a port's name as suffix.
9. **Threads.** v2 harvests sequentially. `dom.py` is the only module that creates lxml parsers, one per thread (`threading.local`), so the pipeline is safe in the bench's pool by construction. ruff TID251 bans lxml's parser constructors and `*fromstring` elsewhere; whether it catches attribute access is **(unverified)**, else a test. bs4 is used with `"html.parser"` only. The bench keeps its `initializer` for third-party parsers.
10. **Crawl.** `page` and `crawl` share one loop over a `Frontier` (`crawl.py`, pure, with a `CrawlScope` whose fields are ticket 19's). `discover.py` is pure and resolves against `dom.base_url`, which fixes ticket 03's pgmig bug by construction. Discovery reads the `Dom` (the rendered one when there was a render) before `extract` mutates it.
11. **Output.** `manifest.py` holds the data (`PageRecord`, `Outcome`, `Origin`, `RunInfo`, JSON). `output.py` has a concrete `OutputDir` (slugs, `write_page`, atomic `write_manifest`, `image_sink`) and no Protocol. `summary.py` is pure and `cli.py` prints its result. `ExitCode.PARTIAL = 3` and `exit_code_for(records)`.
12. **Fakes.** One per port in `tests/fakes.py`, programmable and recording `calls`. An unprogrammed URL fails the test, and `FakeFetcher.site(…)` answers 404 for `robots.txt`/`sitemap.xml` unless given. Value builders go in `tests/helpers.py`. Real adapters are tested in `integration`, and the bench's `SnapshotFetcher`/`SnapshotRenderer` are not fakes.
    - 12b. Fakes are exposed as pytest fixtures. `monkeypatch`/`pytest-mock` only for what is not a port. No time plugin: `FakeClock` is enough.
    - 12c. **`pytest-httpserver`** for HTTP-level integration tests (and for serving pages to `ChromeRenderer`), plus a raw-socket helper for `connection_error` and `connect_timeout`. **This amends 08 #15** (`ThreadingHTTPServer`), approved by the human: both are real local servers, so 08's intent (independent of the client, no `respx`) holds, with less of our own code.
13. **External tools** enter through `Converter`. `SubprocessConverter`, `Htmd` and `Xberg` live in `bench/`. A full extractor pairs with `MainContent(selectors=())` (body). `convert.py` holds `Converter`, `ConversionError`, `Markdownify` and `code_language()`. Rejected: a second `FullExtractor` Protocol.
14. **The bench.** `ExtractorSubject(name, extractor)` measures the pipeline, with variants built by `dataclasses.replace(DEFAULT_EXTRACTOR, …)`. `WebharvestSubject` runs `harvest()` with snapshot adapters and makes the `diagnostic*` and `discovery` keys scorable. Config ids are unchanged, and each port deletes its prototype and passes `bench verify`.
15. **Module map:** flat, 24 modules (table in the ADR). The pipeline cluster is the first candidate for a `webharvest/extract/` subpackage under 08 #2's trigger.
16. **Slices**, created as tickets 22–33 (below). The map's "Readability.js injection under strict CSP" fog is **obsolete**: with one Python converter there is no JS-side boundary extractor to inject. "Headless runtime choice" moves into slice 29.

Implementation slices, in order (`Blocked by` in each ticket):

| # | Slice | Blocked by |
| --- | --- | --- |
| [22](22-pipeline-core.md) | Minimal pipeline in the package, measured by the bench | 12 |
| [23](23-fetch-and-gate.md) | Fetch layer and gate | 12 |
| [24](24-page-end-to-end.md) | `webharvest page` end to end | 22, 23 |
| [25](25-port-prepass.md) | Pre-pass and absolute URLs | 22 |
| [26](26-port-metadata.md) | Metadata reader and ISO 8601 dates | 22, 24 |
| [27](27-body-images.md) | Body images | 24 |
| [28](28-loss-detector.md) | Loss detector, calibrated | 25 |
| [29](29-render-escalation.md) | Render and escalation | 24 |
| [30](30-politeness-robots.md) | Politeness and robots | 24, 20 |
| [31](31-crawl-discovery.md) | Crawl and discovery | 30, 19 |
| [32](32-wayback.md) | Wayback | 30 |
| [33](33-webharvest-bench-subject.md) | webharvest as a bench subject | 27, 28, 29, 31 |

Tickets 19 and 20 (values of the crawl and access options) block only 31 and 30. Ticket 18 (composite sources) is judged after real runs and blocks nothing here.
