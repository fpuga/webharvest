# 0001. Package seams: one `harvest` seam, a pure `Extractor` pipeline, four ports

## Status

Accepted, 2026-12-16 ([ticket 12](../../.scratch/harvester-v2/issues/12-package-seams.md), grilling with the human). The module map, the per-page flow and the signatures below are the design as decided on that date; the package as it is today is in [architecture](../contributors/architecture.md) ([ticket 37](../../.scratch/harvester-v2/issues/37-code-docs-coherence.md)).

## Context

- The stages and their order are fixed by [ticket 06](../../.scratch/harvester-v2/issues/06-extraction-strategy.md) §3: gate → escalation check → pre-pass → main content → body images → converter → Markdown post-processing, with metadata read from the original DOM. 06 §11 requires the bench to import these stages and to build them from explicit configuration, so that re-measuring is `bench run`.
- The output contract is fixed by [ticket 04](../../.scratch/harvester-v2/issues/04-output-contract.md): `manifest.json` is the source of truth, written even on interruption, and exit codes depend on requested vs. discovered URLs.
- [Ticket 08](../../.scratch/harvester-v2/issues/08-scaffolding-decisions.md) #2 left a provisional flat module list and a dependency rule: only `cli.py` reads configuration, prints and builds adapters. #15 put httpx behind a `Fetcher` Protocol.
- Verified in the bench code (2026-12-16): every prototype stage parses and re-serialises the HTML as a string (`bench/scope.py`, `bench/prepass.py`, then bs4 for markdownify). The bench already compares four converters on the same main content (`scope-htmd`, `scope-markdownify`, `scope-xberg`, plus markitdown), and wraps binaries with `bench/extractors/_subprocess.run_tool`.
- Verified in [ticket 17](../../.scratch/harvester-v2/issues/17-bench-lxml-thread-crash.md): a thread whose first lxml parse goes through a shared parser adopts another thread's libxml2 dictionary and corrupts the heap (minimal reproducer 100/100 vs 0/100). The bench will run webharvest's pipeline inside its thread pool.

## Decision

The CLI calls one deep module, `harvest`. `harvest` orchestrates I/O through four ports (`Fetcher`, `Renderer`, `ImageSink`, `Converter`) and runs a pure, explicitly configured `Extractor` pipeline that the bench imports and varies. Everything else is pure functions or frozen dataclasses in a flat package.

### The `harvest` seam

- `harvest(request: HarvestRequest, *, fetcher: Fetcher, renderer: Renderer | None) -> HarvestReport`. `HarvestRequest` carries the URLs, `page` or `crawl`, `out_dir`, the render mode, `download_images` and `wayback`. Tickets 19 and 20 add their options as fields.
- `harvest` writes the output directory itself, through `OutputDir`, and rewrites `manifest.json` atomically after each page. `HarvestReport` holds the manifest records and the run block, not the Markdown.
- `cli.py` translates flags and environment variables into a `HarvestRequest`, builds the adapters, prints `summary(report)` and returns `exit_code_for(records)`. `renderer=None` means no Chrome: with `--render always` the CLI exits 2 before any network work.
- `page` and `crawl` share one loop over a `Frontier`. `page` loads the requested URLs with discovery off.

### Per page, in `harvest`

static fetch (always first, also with `--render always`) → `gate(response)` → `parse` → discovery and `escalation_signals` on that `Dom` (read-only) → render if `always`, or if `auto` and a signal fired → `gate` and `parse` of the rendered result → `extract`. Wayback and robots are orchestrated here too.

### The `Extractor` pipeline (`extract.py`)

```python
@dataclass(frozen=True)
class Extractor:
    # DomStep = Callable[[Dom], None]: mutates the tree in place.
    prepass: tuple[DomStep, ...]
    # selectors and min_text_share; selectors=() selects the body.
    main_content: MainContent
    # The only stage with a Protocol.
    converter: Converter
    # MarkdownStep = Callable[[str], str]; empty in v2.
    postprocess: tuple[MarkdownStep, ...]
    # Thresholds as fields.
    loss: LossDetector

    def extract(self, dom: Dom, *, images: ImageSink) -> Extraction: ...
```

- `DEFAULT_EXTRACTOR` is the only one `harvest` uses. There is no parameter or knob to change it (06 §10).
- Inside `extract`:
  1. `read_metadata(dom)` reads the untouched tree.
  2. The pre-pass steps mutate it.
  3. `MainContent.select` picks the element.
  4. The body-image stage calls `images.localise(src, index)` per `<img>`.
  5. The converter receives the main content serialised as `str`.
  6. The post-processing steps run in order.
  7. `LossDetector.check(html, markdown)` compares the converter's input with the **final** Markdown, after post-processing. This refines 06 §8, with the human's approval; with post-processing empty it changes nothing in v2.
- `Extraction` holds the Markdown, the metadata, the diagnostics and the `extractor` label of the frontmatter.
- A stage that reports returns `tuple[Diagnostic, ...]`, empty when there is nothing to say, and `extract` concatenates them. The loss detector emits `no_content` or `suspected_loss`.

### The DOM (`dom.py`)

- `Dom` is an anemic frozen dataclass: `root` (the lxml `HtmlElement`, mutable in place), `base_url` (`<base href>` resolved against the final URL) and `had_doctype`.
- `parse(html, url) -> Dom` always returns a `Dom`. Input with no element gives the `Dom` of an empty document, which follows the normal path to `no_content`.
- `serialise` and `visible_text` live in the same module.
- **One parse per page**: the lxml tree flows through the stages, and only the converter and the loss detector receive text.
- `dom.py` is the only module that creates lxml parsers, one per thread (`threading.local`). ruff `TID251` bans lxml's parser constructors and `*fromstring` functions elsewhere in `src/` (whether TID251 catches attribute access is **(unverified)**; else a test enforces it). bs4 is used only with `"html.parser"`.

### Ports

| Port                       | Interface                                                                                                                                             | Adapters                                                                                                                                                     |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `Fetcher` (`fetch.py`)     | `fetch(url) -> Response`; 4xx/5xx are a `Response`; raises `FetchError(diagnostic)` without a response                                                | `HttpxFetcher`; `PoliteFetcher(inner, min_interval, sleep, monotonic)` per-host wrapper; bench `SnapshotFetcher`; `FakeFetcher`                              |
| `Renderer` (`render.py`)   | `render(url) -> Rendered(final_url, http_status, html, waited_for)`; raises `RenderError(diagnostic)`                                                 | `ChromeRenderer`; bench `SnapshotRenderer`; `FakeRenderer`                                                                                                   |
| `ImageSink` (`images.py`)  | `localise(src, index) -> str`, the `src` to write (local path or unchanged); raises `ImageDownloadError`, aggregated into one `image_download_failed` | `DirectoryImageSink` (in `output.py`; `data:` always, `http(s)` only with `download`, downloads through the `Fetcher`); bench `KeepSources`; `FakeImageSink` |
| `Converter` (`convert.py`) | `convert(html: str) -> str`, `label`; raises `ConversionError`                                                                                        | `Markdownify`; bench `SubprocessConverter`, `Htmd`, `Xberg`; a fake only if a slice needs it                                                                 |

- The render is a port of its own, neither a `Fetcher` nor a pipeline stage. It returns a different value, fails differently, costs differently and may be absent, and it produces the pipeline's input instead of transforming it.
- The filesystem and the clock have no Protocol. Filesystem code is tested with `tmp_path`; `sleep` and `monotonic` are injected as functions.
- An external tool, if ever needed, enters through `Converter`. A full extractor that does its own boundary detection is paired with `MainContent(selectors=())`, and the loss detector still checks it.
- **Naming convention**: an adapter is named `<what distinguishes it><Port>` (`HttpxFetcher`, `ChromeRenderer`, `DirectoryImageSink`), and nothing that is not an adapter of a port takes the port's name as suffix. For example, `Wayback` is a client that uses a `Fetcher`, not a `WaybackFetcher`.

### Plain values and pure modules

- `Diagnostic(code, detail)` with `Code` a closed `StrEnum` (`diagnostics.py`).
- `EscalationSignal(kind: SignalKind, evidence: str)` (`escalation.py`), whose text goes into the `rendered` detail.
- `PageRecord`, `Outcome`, `Origin`, `RunInfo` (`manifest.py`).
- `Frontier` and `CrawlScope` (`crawl.py`).
- `links(dom)` and `sitemap_urls(body)` (`discover.py`), resolved against `dom.base_url`.
- `gate(response) -> tuple[Diagnostic, ...]` (`gate.py`), applied to static and rendered responses alike.

### Module map (flat)

`cli`, `config`, `exit_code`, `harvest`, `crawl`, `discover`, `fetch`, `gate`, `robots`, `wayback`, `render`, `escalation`, `dom`, `extract`, `prepass`, `main_content`, `images`, `convert`, `metadata`, `loss`, `diagnostics`, `manifest`, `output`, `summary`.

This replaces 08 #2's provisional list, which it keeps and extends. The package stays flat under 08 #2's trigger (more than about 3 subcommands, or a module past about 400 lines). The first candidate subpackage is the pipeline cluster (`dom`, `prepass`, `main_content`, `images`, `convert`, `metadata`, `loss`, `extract` → `webharvest/extract/`).

### The bench

- The bench's `Extractor` Protocol is renamed `Subject`. Two adapters import webharvest:
  - `ExtractorSubject(name, extractor)` runs `parse` and `extract` with `KeepSources`. Its variants are `dataclasses.replace(DEFAULT_EXTRACTOR, …)`: another converter, `prepass=()`, other thresholds.
  - `WebharvestSubject` runs `harvest()` with the snapshot adapters, which makes the diagnostic and discovery assertions scorable.
- The text-to-text pre-pass for third-party subjects is `serialise` of `PREPASS_STEPS` applied to `parse(html, url)`.
- Each port deletes its bench prototype and must pass `bench verify`. The bench keeps its thread-pool `initializer` for third-party parsers.

### Tests

- One in-memory fake per port in `tests/fakes.py`, which returns what it is programmed with and records `calls`. Fakes are exposed as pytest fixtures in `conftest.py`. An unprogrammed URL fails the test; `FakeFetcher.site(…)` answers 404 for `robots.txt` and `sitemap.xml` unless given.
- `monkeypatch` or `pytest-mock` only for what is not a port; never `unittest.mock` on a port.
- Integration tests use `pytest-httpserver`, plus a raw-socket helper for `connection_error` and `connect_timeout`. This amends 08 #15's `ThreadingHTTPServer`, with the human's approval: both are real local servers, independent of the client.

## Consequences

- **Easier:**
  - The CLI stays a thin translator. Tests of `harvest` cross the same seam it does, with fakes and `tmp_path`.
  - The pipeline is pure and tested with in-memory HTML.
  - Upgrading markdownify, adding corpus pages or calibrating the detector is building an `Extractor` variant and running `bench run`.
  - webharvest itself becomes a bench subject.
  - Thread safety of parsing is a property of `dom.py`, not of its callers.
  - pgmig's relative-link bug (ticket 03) cannot recur: discovery resolves against `dom.base_url`.
- **Harder:**
  - Stages share a mutable tree, so their order inside `extract` is load-bearing: metadata before the pre-pass, discovery and escalation before `extract`.
  - A stage that is not a `Converter` cannot be swapped for an external tool without a new seam.
  - A post-processing step that deliberately removes content will have to be reconciled with the loss detector's structural counts.
- **Revisit when:**
  - a second main-content algorithm appears (then `MainContent` becomes a Protocol);
  - v2 needs concurrent harvesting (parsing is ready, `ChromeRenderer` and `PoliteFetcher` are not);
  - a module passes about 400 lines, or the CLI grows past about 3 subcommands (subpackages, starting with the pipeline cluster);
  - an external converter ships in the CLI (move `SubprocessConverter` into `convert.py`).
