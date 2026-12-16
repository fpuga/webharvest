# Minimal pipeline in the package, measured by the bench

Type: task (AFK)
Status: resolved
Blocked by: 12
Label: wayfinder:task

## Question

Put the first stages of the extraction pipeline into `src/webharvest/` and make the bench measure them instead of its prototypes.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Choose the extraction strategy](06-extraction-strategy.md) §2, §3, §5; [Should `bench/` have unit tests?](16-bench-unit-tests.md); [ticket 17](17-bench-lxml-thread-crash.md).

Scope:

- `dom.py`: `Dom(root, base_url, had_doctype)`, `parse` (always a `Dom`; empty document for input without elements), `serialise` (doctype only if the source had one), `visible_text`; one lxml parser per thread (`threading.local`). ruff `TID251` bans lxml parser constructors and `*fromstring` outside `dom.py`; verify it catches attribute access (`html.fromstring` after `from lxml import html`), else enforce with a test.
- `diagnostics.py`: `Code` (closed `StrEnum`, 04's list) and `Diagnostic(code, detail)`.
- `main_content.py`: `MainContent(selectors, min_text_share)` with `select(dom)`, ported from `bench/scope.py` with its tests; `selectors=()` gives the body.
- `convert.py`: `Converter` Protocol, `ConversionError`, `Markdownify` (06's options), `code_language()` ported with its tests; bs4 with `"html.parser"` only.
- `extract.py`: `Extractor` (with `prepass=()`, `postprocess=()` and no image or loss stage yet), `Extraction`, `DEFAULT_EXTRACTOR`, `DomStep`, `MarkdownStep`; the `extractor` label (`main(main)+markdownify 1.2.4`).
- Bench: rename the `Extractor` Protocol to `Subject`; add `ExtractorSubject(name, extractor)`; turn `SubprocessConverter`, `Htmd` and `Xberg` into `Converter` adapters in `bench/`; rebuild the `scope-*` configs with `dataclasses.replace(DEFAULT_EXTRACTOR, …)`; delete `bench/scope.py` and `code_language()` from the bench; move their tests to `tests/test_<module>.py`.

Done when `bench verify` passes with `results.json` unchanged (or every moved row explained in the Answer), and `scripts/lint.sh` and `scripts/test.sh` pass. Update `docs/contributors/testing.md` ("What gets tests") and `bench/README.md` in the same commit.

## Answer

Resolved on 2026-12-16, AFK, test-first through the public interfaces (`/tdd`). Nothing in a `## Answer` or in ADR 0001 was reopened; the choices the ticket left open are listed below with the reason for each. Versions: lxml 6.2.1, markdownify 1.2.4, beautifulsoup4 4.15.0, ruff 0.17.6 (`uv.lock`).

### What the package has now

- **`dom.py`**: `Dom(root, base_url, had_doctype)`. `parse(html, url)` always returns a `Dom`: input with no element (`""`, whitespace, a lone comment or doctype) gives the `Dom` of `<html><body></body></html>`, with the source's doctype if it had one (without it lxml would write its HTML 4 default). `base_url` is the first `<base href>` resolved against `url`, else `url`. `had_doctype` uses the bench pre-pass's `SOURCE_DOCTYPE` rule (after a BOM, XML declaration or comments). `serialise(dom)` writes the doctype only if the source had one; lxml puts a newline after it, as the bench pre-pass already did. `serialise_elements(elements)` gives the main content's HTML, one element per line. `visible_text(element)` excludes `script`, `style` and `noscript`, with whitespace runs as one space. One `HTMLParser(encoding="utf-8")` per thread (`threading.local`).
- **`diagnostics.py`**: `Code`, a `StrEnum` with ticket 04's 19 codes (`render_unavailable` once, though 04 lists it under two outcomes), and `Diagnostic(code, detail)`. No pipeline stage reports yet.
- **`main_content.py`**: `MainContent(selectors, min_text_share)` with `MARKED_REGIONS` and `MIN_TEXT_SHARE` (0.1, with 06's Percona note) as module constants, and `DEFAULT_MAIN_CONTENT`, the rule `DEFAULT_EXTRACTOR` uses. `select(dom)` returns `Selection(elements, marked)`.
- **`convert.py`**: the `Converter` Protocol (`label`, `convert(html) -> str`), `ConversionError`, `code_language()` and `Markdownify`. `Markdownify` drops `script` and `style`, uses `code_language` as `code_language_callback`, strips the result, and turns `RecursionError` into `ConversionError`. bs4 parses with `"html.parser"` only.
- **`extract.py`**: `DomStep`, `MarkdownStep`, `Extraction(markdown, extractor)`, `Extractor(prepass, main_content, converter, postprocess)` with `extract(dom)`, and `DEFAULT_EXTRACTOR`, which has no pre-pass and no post-processing.
- **Dependencies**: `lxml`, `markdownify` and `beautifulsoup4` (which `convert.py` imports directly) moved from the `bench` group to `[project] dependencies`, at the same exact versions. No version in `uv.lock` moved.

### Choices the ticket left open

1. **`select` returns the outermost matches, not one element.** 06 §5 keeps every outermost `main`/`article`/`[role=main]` match, in document order (the old `scope()` joined them with `\n`), so `Selection.elements` is a tuple. `Selection.marked` says whether that is the page's marked region or the whole body, which the `extractor` label needs. The ADR's "picks the element" is read as "picks the main content".
2. **The `extractor` label** is `main(main)+<converter label>` when the marked region was used and `main(body)+…` otherwise: the two forms ticket 04 gives, with `main` for any marked region (also an `article` or `[role=main]`).
3. **Selectors are XPath expressions** (`//main`, `//article`, `//*[@role='main']`), as in `bench/scope.py`. CSS selectors would need the `cssselect` dependency for three selectors.
4. **`serialise_elements` leaves out each element's tail.** lxml's `tostring` includes, by default, the text that follows an element, which is outside the main content (`<main>…</main> Share this <footer>`). Probe: a full offline run with and without the tail gave byte-identical results documents, so the fix moves nothing on the corpus. Tested in `tests/test_dom.py`.
5. **`Extraction` holds no `metadata` or `diagnostics` yet, and `extract` takes no `images`**: no stage produces them until 26, 27 and 28, and the ticket excludes the image and loss stages. Each slice adds its own field.
6. **`Extractor` fields have no defaults**: `DEFAULT_EXTRACTOR` spells out every stage, so a variant states what it changes (06 §11, explicit configuration).
7. **`Markdownify` keeps two of 06's options as fields** (`heading_style`, `keep_inline_images_in`, with 06's values as defaults), so its repr describes the configuration in the bench results. The code-language rule and the dropped tags are fixed. This adds no flag or environment variable (06 §10).
8. **Bench converters.** `SubprocessConverter(tool, arguments, binary)` in `bench/extractors/_subprocess.py` wraps `run_tool`, which raises `ConversionError` for it (its `error` parameter). Its label comes from `--version`, so a missing binary still stops `run` and `verify` before they start. htmd is the instance `HTMD` in `bench/extractors/rust.py`, not an `Htmd` class, because a class would add nothing to `SubprocessConverter`. `Xberg` is in `bench/extractors/python_libs.py`. `ExtractorSubject(name, extractor)` is in the new `bench/extractors/pipeline.py`. It is the only place that turns `ConversionError` into `ExtractorError` (a scored `error`, or the missing-tool exit for `version`), so an error's `reason` keeps the prototypes' format (`exit 1: …` for htmd, `xberg: ConversionError: …`). Its `command` lists the stages in order: the pre-pass and post-processing steps by `__qualname__` (a function's repr holds an address), the main content and the converter by their reprs; with no steps it is `webharvest: <repr of main_content> → <repr of converter>`. Its `version` is the converter's label.
9. **`Config.extractor` was renamed `Config.subject`**, with the Protocol. The results key stays `"extractor"`, so the results schema and `report.py` are unchanged.
10. **`bench/metadata.py`**, the other user of `bench/scope.py`, now parses with `webharvest.dom.parse`, with the page URL (`read_metadata(html, url)`), and reads the byline and `<time>` inside `DEFAULT_MAIN_CONTENT.select(dom).elements`. Its own module-level parser is gone. Its tests pass with the URL added (two test names renamed from "scope"), and its `+meta` rows are byte-identical.

### Verification

- **ruff `TID251` catches attribute access: verified.** Probe in the scratchpad with ruff 0.17.6 and `banned-api` entries for `lxml.html.fromstring`, `lxml.html.HTMLParser` and `lxml.etree.fromstring`. It flagged `html.fromstring(…)` after `from lxml import html`, `html.HTMLParser()`, `etree.fromstring(…)` after `from lxml import etree`, `lxml.html.fromstring(…)` after `import lxml.html`, the alias `lh.fromstring(…)`, and `from lxml.html import fromstring as fs` (at the import). Only `getattr(html, "fromstring")` was not flagged. So the rule lives in `ruff.toml` and needs no test. It bans lxml's parser classes, its module-level shared parsers (`lxml.html.html_parser`, `xhtml_parser`) and its parse functions (`*fromstring`, `fragments_fromstring`, `parse`, `etree.HTML`/`XML`/`fromstringlist`), with `"!src/**"` and `src/webharvest/dom.py` exempt. Checked after configuring it: a temporary `src/webharvest/_probe_tid.py` calling `html.fromstring` was flagged, and `dom.py`, `bench/prepass.py` and the tests were not. The extra parse functions widen the ticket's "parser constructors and `*fromstring`" a little: they parse too.
- **One parser per thread.** `tests/test_dom_threads.py` (integration) runs ticket 17's reproducer pattern in a spawned child process: 8 threads whose first parse is `dom.parse`. It passes. Mutation check: with `_parser()` returning one module-level parser, it failed 3 runs out of 3.
- **`bench verify`, before**: "results.json is up to date" (34 s, `--jobs 8`).
- **`bench verify`, after the change**: the diff is 8 `command` strings plus 34 rows, all `scope-xberg+pp@static|rendered`. Per-row comparison, script in the session scratchpad: only `output_sha256` and `output_chars` moved, every output got shorter (for example Altova whatsnew 66,975 → 49,692 characters, xsql iframe 77 → 22), **no assertion outcome moved**, and the corpus fingerprint is equal. `scope-htmd*`, `scope-markdownify*` and both `+meta` rows are byte-identical, and so is every third-party row.
  - **Why xberg moved:** `ScopeXberg` passed the page URL as html-to-markdown's `base_url`, which made relative links absolute. The `Converter` port (ADR 0001) takes the HTML only, so xberg now keeps relative links relative. Making URLs absolute belongs to webharvest's pre-pass (06 §4, ticket 25), and the scorer resolves URLs itself, so no score moved.
  - **Why the `command` strings moved:** they are now the reprs of webharvest's stages instead of hand-written prototype descriptions.
- **Regenerated**: `uv run python -m bench run`, then `timings.json` restored from git (only its runtimes moved), then `uv run python -m bench report`. `RESULTS.md` changes only in the `command` column of C8, C16, C19, C22 and C26–C29, with no score. The new `results.json` is identical, keys sorted, to the probe run's. `uv run python -m bench verify` then passes: "results.json is up to date".
- `./scripts/lint.sh` and `./scripts/lint.sh --all` are clean (ty could not resolve `from lxml import etree`, so `dom.py` uses `lxml_html.etree.ParserError`, as the bench does). `./scripts/test.sh`: 275 passed, coverage of `src/webharvest` 100 % (222 statements); the gate went from 90 % to 92 % (testing.md, ratcheting).

### Tests moved and added

- `tests/test_bench_scope.py` → `tests/test_main_content.py`, adapted to `MainContent.select`. The empty page now gives the empty body, not `""`. New tests: outermost matches in document order, `marked`, and `selectors=()`.
- The `code_language` tests in `tests/test_bench_python_libs.py` → `tests/test_convert.py`, unchanged, plus a test per `Markdownify` behaviour (ATX, dropped tags, images in cells, alt outside them, fences with and without a language, recursion, label).
- New: `tests/test_dom.py`, `tests/test_dom_threads.py`, `tests/test_diagnostics.py` (`Code` equals 04's list), `tests/test_extract.py` and `tests/test_bench_pipeline.py` (`ExtractorSubject`'s `command` with steps and its error translation, which `bench verify` cannot see: no config has steps and no row is an error). `FakeConverter` was added to `tests/fakes.py`, with a `fake_converter` fixture in `tests/conftest.py`.
- `docs/contributors/testing.md` ("What gets tests") and `bench/README.md` (subjects, the `scope-*` configs as webharvest's pipeline, xberg without `base_url`, the bench pre-pass in `+pp` configs) were updated in the same commit as the bench change.

### For later tickets

- **25 (pre-pass):** once `DEFAULT_EXTRACTOR` has a pre-pass, the `scope-*+pp` configs would run two pre-passes (the bench's on the text, then the pipeline's). Decide there how the `+pp`/no-`pp` pairs map to `DEFAULT_EXTRACTOR` and `replace(…, prepass=())`. `ExtractorSubject.command` already names the steps, so the `command` column will show them.
- **24 (`page`):** `Extractor.extract` lets `ConversionError` propagate; `harvest` decides what it becomes (`no_content` with the reason in `detail` is the obvious reading of 04).
- **26 (metadata):** `bench/metadata.py` already reads webharvest's main content.

### Changes the ticket did not ask for

- `serialise_elements` drops element tails (choice 4, probed: no row moved).
- `Config.extractor` was renamed `Config.subject` in `bench/runner.py`; the fakes in `tests/test_bench_runner.py` were renamed `EchoSubject` and `SharedParserSubject`. In `bench/configs.py` the pipeline subjects are `PIPELINE_HTMD`, `PIPELINE_MARKDOWNIFY` and `PIPELINE_PYTHON_CONVERTERS` ("scope" is reserved for crawl scope, `CONTEXT.md`); the config ids keep `scope-*`.
- `bench/metadata.py` was moved onto `webharvest.dom` and `webharvest.main_content` (choice 10); its module-level parser is gone, and `read_metadata` takes the page URL.
- `DEFAULT_MAIN_CONTENT` in `main_content.py`, so `bench/metadata.py` reads the main content without reaching through `DEFAULT_EXTRACTOR`.
- `run_tool` takes the exception to raise (`error`), so `SubprocessConverter` raises `ConversionError` without converting the bench's `ExtractorError`.
- The coverage gate in `scripts/test.sh` went from 90 % to 92 %.
- `beautifulsoup4` is declared as a runtime dependency (it was transitive through markdownify).
- `Markdownify` has option fields (choice 7).
- The TID251 ban list also covers lxml's module-level parsers and `parse`, `etree.HTML`, `etree.XML` and `fromstringlist`.
- `docs/contributors/python-code-guidelines.md` gained a bullet on the parsing rule (only `dom.parse`, TID251, bs4 with `"html.parser"`).
- `bench/model.py`: the docstrings of `Page` and `ExtractorError` say "subject".
