# Pre-pass and absolute URLs

Type: task (AFK)
Status: resolved
Blocked by: 22, 37
Label: wayfinder:task

## Question

Port the DOM pre-pass into `src/webharvest/prepass.py` as `DomStep`s, with its tests, and widen the link rewriting to absolute URLs.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Choose the extraction strategy](06-extraction-strategy.md) §4; [Harden the bench pre-pass and runner](14-harden-bench-prepass-runner.md) (agreed rules); [ticket 16](16-bench-unit-tests.md) (the prototypes' bar).

Scope:

- `PREPASS_STEPS`: the seven transformations of `bench/prepass.py`, each a `DomStep`, in order; `DEFAULT_EXTRACTOR` uses them.
- Every `href` and `src` resolved against `dom.base_url`.
- Bench: the text-to-text pre-pass for third-party subjects becomes `serialise` of `PREPASS_STEPS` applied to `parse(html, url)`; delete `bench/prepass.py`; its tests move to `tests/test_prepass.py`.

Done when `bench verify` passes or every moved row is explained in the Answer (expected: none, since the scorer already resolves URLs).

## Answer

Done on 2026-12-16, test-first (`/tdd`), and reworked on 2026-12-17 after a two-axis review (see [Review](#review)), in three commits: `feat(url)` (`c6af2e8`), `fix(bench)` (`06e5f01`) and `feat(prepass)` (`912ea38`). Facts below were checked by running the code; the commands are given.

### What was built

- **`src/webharvest/prepass.py`**: `PREPASS_STEPS`, run by `DEFAULT_EXTRACTOR`, and `DomStep`, which moved there from `extract.py` (`extract.py` imports `PREPASS_STEPS`, so `prepass.py` importing `DomStep` back was a cycle). The seven transformations of `bench/prepass.py` became seven `DomStep`s in their order (`icons_to_text`, `class_markers`, `lazy_images`, `unhide`, `unwrap_details`, `drop_permalinks`, `normalise_nbsp`), with ticket 14's agreed rules unchanged. The prototype's `#anchor` rewriting, which lived inside its permalink step, is now its own step, **`absolute_urls`**, in the same place (after `drop_permalinks`, before `normalise_nbsp`): eight steps in all. Two orders are load-bearing and written in `PREPASS_STEPS`' docstring: `lazy_images` before `absolute_urls` (the real `src` gets resolved), and `drop_permalinks` before it (it reads `href="#…"`).
- **Every `href` and `src`** on any element is resolved against `dom.base_url` (`<base href>` resolved against the final URL, else the final URL). Empty values and values that cannot be parsed (an unclosed IPv6 host) are left as they are; absolute ones, `data:`, `mailto:` and `javascript:` too. `srcset` and other URL attributes are not touched: markdownify reads `src` and `href` only, and ticket 14 found no `img` with only `srcset`.
- **In-page links stay on the page under a `<base>`**, unlike a browser: with `<base href="/">`, `#top` becomes the page's URL plus `#top`, not `/#top`, the home page. `Dom` keeps the page's URL (`Dom.url`) for it. The first version followed the `<base>`, as a browser does and as 06 §4's wording reads; the human chose the page on 2026-12-17 (see [Review](#review)), which is also what the prototype did. On the corpus only apgdiff's two pages have a `<base>`, and neither has a `#` link, so nothing differs there (checked with `grep -o '<base [^>]*>'` and `grep -o 'href="#[^"]*"'` over every snapshot).
- **`url.resolve(base, url)`**, not asked for, in a new module `src/webharvest/url.py` (URL arithmetic, no tree: not `dom.py`'s job): RFC 3986 §5.2 resolution, also used for `Dom.base_url` and by the bench's scorer. `urllib.parse.urljoin` drops empty path segments, and so does httpx's `URL.join` (both probed on Python 3.14.2):
  `urljoin("https://web.archive.org/web/20220819115703id_/https://www.apexsql.com/sql-tools-diff.aspx", "images/a.png")` gives `…id_/https:/www.apexsql.com/images/a.png`, a broken URL. The first bench run with `urljoin` showed it: readability-turndown, which resolves like a browser, had written `https://` on the Wayback page, and the pre-pass broke it. `resolve` is tested against every normal and abnormal example of RFC 3986 §5.4 plus the Wayback case, keeps an empty `?` or `#`, and leaves absolute URLs as they are.
- **Tests**: `tests/test_bench_prepass.py` → `tests/test_prepass.py` (`git mv`), helpers rewritten to run `PREPASS_STEPS` on `parse(html, url)`. Four expectations changed from relative to absolute `src`, as the widening requires. Negatives added where a transformation had none (ticket 16's bar): `<summary>` outside `<details>`; `visibility: hidden` without text; a heading link with text and a `#` link outside headings; NBSP in an attribute. New: `TestAbsoluteUrls`, the icon label after a sibling element, and a `role=img` root. The doctype and empty-page tests were about the text output, so they moved to the bench's `prepass_html` (`tests/test_bench_pipeline.py`); the empty-page test in `test_prepass.py` checks that the steps leave an empty document. `extract`, `harvest` and CLI tests: absolute links and images in the page's Markdown, resolved against the final URL after a redirect (CLI: a real 301 through `pytest-httpserver`). Each of these fails with `prepass=()` (probed by emptying `DEFAULT_EXTRACTOR.prepass`).

### The bench

- `bench/prepass.py` is deleted. `Config(subject, prepass: bool, input)`: the subject is always built **without** the pre-pass, and `Config.measured` adds it with `with_prepass()` (`bench/extractors/pipeline.py`):
  - an `ExtractorSubject` gets `PREPASS_STEPS` as its pipeline's own pre-pass, on the tree it parsed, as `webharvest page` does;
  - any other subject, the derived `+meta` rows included, gets `Prepassed`: the HTML becomes `prepass_html(html, url)` = `serialise` of `PREPASS_STEPS` applied to `parse(html, url)`. Its `command` lists the pre-pass steps by name, as an `ExtractorSubject`'s does, then the wrapped subject's command. The derived rows keep reading pre-passed HTML for their metadata, as before.
- **Which configs inherited the pre-pass from `DEFAULT_EXTRACTOR`:** all five `scope-*` subjects were built from it with `dataclasses.replace` (`scope-htmd`, `scope-markdownify`, `scope-xberg`, and the bodies of the two `+meta` rows). So `scope-htmd@static` and `scope-htmd@rendered`, the two "without pre-pass" pipeline variants, would have run it. They are now built from `EXTRACTOR_WITHOUT_PREPASS = replace(DEFAULT_EXTRACTOR, prepass=())` in `bench/configs.py`, so they still run without it. `scope-markdownify+pp` is exactly `DEFAULT_EXTRACTOR` (`test_a_pipeline_gets_the_pre_pass_as_its_own_stages`).
- An empty page through `prepass_html` becomes the empty document `<html><body></body></html>`, where the prototype returned its input (ticket 14, finding 5). That is what webharvest sees; no snapshot is empty.

### `bench verify`

Baseline `verify` passed before any change. After it, `verify` showed **no moved assertion, status, reason or detail**: only the `command` of the six `scope-*+pp` configs (they now list the eight steps) and the `output_sha256`/`output_chars` of 197 outputs. Re-baselined with `bench run`; `verify` passes.

| Config | Outputs changed |
| --- | --- |
| `markitdown+pp@static` | 31/37 |
| `scope-htmd+pp@static`, `scope-htmd+meta+pp@static`, `scope-markdownify+pp@static`, `scope-markdownify+meta+pp@static` | 30/37 each |
| `scope-xberg+pp@static` | 28/37 |
| `scope-htmd+pp@rendered`, `scope-markdownify+pp@rendered`, `scope-xberg+pp@rendered` | 6/6 each |

Probe: the old and new Markdown were compared after resolving every `](url` with `resolve` against the case's final URL and collapsing table padding (longer URLs widen columns). Every change is URL resolution except two:

- `markitdown+pp@static` on `apexsql-diff-product-wayback`: markitdown percent-encodes the `:` of the embedded URL in link targets (`…id_/https%3A//www.apexsql.com/…`). It is its own escaping, and the scorer unquotes.
- `scope-markdownify+pp@static` on the two Altova pages: one extra empty list bullet in the footer. The in-DOM pipeline converts libxml2's first parse, where an unclosed `<li class="list-inline-item">` holds the next `<li>`. The prototype's text round-trip re-parsed lxml's serialisation, and there the two are siblings (`serialise(parse(x))` re-parsed is not idempotent on that page: probed). The in-DOM tree is what `webharvest page` converts.

The tools that resolve URLs themselves (trafilatura, defuddle, Readability + turndown, readability-lxml + xberg, mdream) did not change at all.

After the review's rework, `verify` against that baseline showed only the `command` of the 11 configs that `Prepassed` wraps (seven `+pp@static` third-party tools, `mdream-minimal+pp@rendered`, `defuddle+pp@rendered` and the two `+meta` rows), which now list the pre-pass steps; no output, assertion, status, reason or detail, so the scorer's switch to `url.resolve` moved nothing (no snapshot case asserts a link or image on a Wayback page). Re-baselined with `bench run`.

### Verification

- `./scripts/format.sh --quiet`, `./scripts/lint.sh --all`: clean, the module-map check included.
- `./scripts/test.sh`: 503 passed, coverage of `src/webharvest` 100 % (gate unchanged).
- `uv run python -m bench verify`: "results.json is up to date".

### Left for other tickets

- Comments in [Body images](27-body-images.md), [Loss detector](28-loss-detector.md), [Crawl and discovery](31-crawl-discovery.md) and [Wayback](32-wayback.md) about what they inherit from this one.

### Changes the ticket did not ask for

- `url.resolve` (RFC 3986) in a new module, and `Dom.base_url` resolved with it.
- `Dom.url`, the page's final URL, which in-page links resolve against.
- The bench's scorer resolves with `url.resolve` instead of `urljoin` (`fix(bench)`, with a regression test on a Wayback page).
- `absolute_urls` as its own step, so `PREPASS_STEPS` has eight steps.
- The new negative tests and the two edge tests of the icon step.
- The bench's `Config.prepass` became a `bool`, with `Config.measured`, `Prepassed`, `prepass_html`, `with_prepass` and `EXTRACTOR_WITHOUT_PREPASS`.
- `Prepassed.command` lists the pre-pass steps.
- `EchoSubject`, the bench's fake `Subject`, defined once in `tests/fakes.py` with an `echo_subject` fixture, instead of once per test file.
- An empty page through the bench's text pre-pass becomes an empty document instead of being returned unchanged.
- Docstrings: `BodyPlusDeclaredMetadata` (absolute links keep their path, which `bench/metadata.py` reads), and the runner's thread-pool note (the pre-pass no longer has a shared parser).

### Review

A two-axis review (standards, spec) on 2026-12-17 of the first version, commits `5de199a` and `805c2c6`, which the three above replace. Applied:

- `5de199a` gave `DEFAULT_EXTRACTOR` the pre-pass while the bench still ran its prototype on top: every `scope-*+pp` config ran the pre-pass twice, `scope-htmd@static` ran it, and `bench/README.md` and `testing.md` described the prototype until `805c2c6`. The port, the bench and their docs now change in one commit.
- `architecture.md` repeated one of the pre-pass's rules, and `bench/README.md` said the `scope-*` variants are built from `DEFAULT_EXTRACTOR`: fixed.
- Smells: `resolve` moved out of `dom.py` into `url.py`; `DomStep` moved to `prepass.py` (the import cycle); `resolve`'s helpers take one `_Components` instead of a URL and its `urlsplit` result; `Prepassed.command` lists the steps as `ExtractorSubject.command` does; `WITHOUT_PREPASS` renamed `EXTRACTOR_WITHOUT_PREPASS`; one `EchoSubject`; the scorer resolves as the pipeline does; `tests/test_prepass.py` runs the steps in one helper.

Kept: `Prepassed` delegates four of its five members, which is a decorator's job. `Extractor.extract` and the bench's `prepass_html` both loop over steps, but over different tuples (the extractor's configured pre-pass, `PREPASS_STEPS`), so a shared helper would name a two-line loop. `with_prepass`'s `isinstance` is a single site.

Decided by the human on 2026-12-17, from the review's two open points:

- **In-page links under a `<base>`** resolve against the page, not the base. For the base: a browser and RFC 3986 do it, one rule for every URL, and 06 §4's wording. For the page: it is what the author meant, the link stays recognisable as in-page (page URL plus fragment), and a single-page app's `<base href="/">` would otherwise send a table of contents to the home page.
- **The derived `+meta` rows** keep reading the pre-passed, re-serialised HTML, so their body may differ from their body subject's `+pp` config (the two Altova pages, one empty bullet); `bench/README.md` now says so. The alternative, the pre-pass on the body subject only and the metadata on the original HTML, needs a second branch in `with_prepass` and a re-baseline, and [ticket 26](26-port-metadata.md) already rebuilds C30 from `ExtractorSubject`. Comment there about C25.
