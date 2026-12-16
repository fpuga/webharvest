# Minimal pipeline in the package, measured by the bench

Type: task (AFK)
Status: open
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
