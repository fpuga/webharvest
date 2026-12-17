# Loss detector, calibrated

Type: task (AFK)
Status: resolved
Blocked by: 25
Label: wayfinder:task

## Question

Add `LossDetector` and calibrate it with the bench.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Choose the extraction strategy](06-extraction-strategy.md) §8 and its 2026-12-16 comment (the detector reads the final Markdown).

Scope:

- `loss.py`: `LossDetector` (thresholds as fields, constants in `DEFAULT_EXTRACTOR`), `check(html, markdown) -> tuple[Diagnostic, ...]` emitting `no_content` or `suspected_loss` (`detail`: the signals and their values, e.g. `text coverage 0.52; li 123→22`).
- Two signals: text coverage and structural counts, as 06 §8 defines them.
- Calibration with `dataclasses.replace(DEFAULT_EXTRACTOR, loss=…)` variants in the bench; expose the measurement separately if the calibration needs the values below threshold.
- Acceptance criterion (06 §8): no `suspected_loss` on corpus pages without real loss, and a hit on a reduced fixture of each loss seen (xberg `<form>`, trailing section, dropped lists). Resolve or drop the counts behind the two C26 false positives (pgCompare pricing headings, ApexSQL KB images).

## Answer

Done on 2026-12-17, AFK, test-first (`/tdd`) at the seams the ticket names: `LossDetector.check` (unit, `tests/test_loss.py`, with three hand-reduced fixtures), `Markdownify.convert`, `Extractor.extract`, `parse_fragment`/`visible_strings` (unit), `harvest` (integration), `--help` (cli), and the bench's `ExtractorSubject`, runner and report. Commits: `06555c6` (`fix(convert)`), `0271d97` (`feat(loss)`), `2d837dc` (`feat(bench)`). One decision in an Answer was changed, with the human's approval: 06 §2's `keep_inline_images_in=["td", "th"]` (decision 1 below; comment in [06](06-extraction-strategy.md)).

### Decisions taken with the human (2026-12-17)

1. **Images: the converter is fixed, the `img` count stays.** Measured on the snapshots, C26's `img` count fired on ApexSQL KB (13→1: 12 "Quick tip icon" images in a `<div>` in a table cell) and on pgCompare pricing (4→1: 3 `loading.gif` in a `<span>` in a cell; 06 §8 had seen only the headings there). markdownify 1.2.4 writes an image that is not a cell's own child, or that is in a heading, as its alt alone: a loss by `CONTEXT.md`'s "Loss", against 04 ("every image stays in place"), and 27's known limit (a saved image nothing links). `Markdownify` now writes every image as `![alt](src "title")` wherever it is (`_ImagesKept`), and its `keep_inline_images_in` field is gone. Probed before asking: only those 2 outputs of C26 (and of C30) change, no assertion moves. Rejected: not counting those images (the detector blind to a real loss), dropping the `img` count (it loses xberg's image hits).
2. **`detail` format**: only the signals that fired, in a fixed order, the coverage with two decimals rounded down and each count named by its tag, `h1-h6` for headings: `text coverage 0.64; h1-h6 32→0; li 123→22; img 41→0; tr 97→0; pre 27→0`. Rejected: every signal always; `headings` instead of `h1-h6`.

The pgCompare pricing heading false positive (10→2) needed no decision: its 8 missing headings are inside `<a>` (linked use-case cards), and Markdown cannot hold a heading inside a link; markdownify keeps their text inside the link (`[### Security and compliance …](…)`, coverage 0.994). They are left out of the count, as 06 §8 already left out what a Markdown table cannot hold.

### What was built

- **`loss.py`** (new): `LossDetector(min_text_coverage, min_count, max_lost_share)` and `DEFAULT_LOSS_DETECTOR` (`MIN_TEXT_COVERAGE = 0.9`, `MIN_COUNT = 3`, `MAX_LOST_SHARE = 0.5`, each with its calibration in its docstring). `check(html, markdown)`: empty Markdown → `no_content` (`the main content gave no Markdown`, unchanged), and nothing else; otherwise `suspected_loss` when a signal fires, `()` when none does.
  - **Text coverage**: the share of the main content's word occurrences (runs of 4+ letters in any script, case-folded) found among the Markdown's words, as a `Fraction`. Text nodes are joined with spaces (`visible_strings`), so adjacent cells do not glue into one word; the Markdown's link and image destinations `](…)` are left out, so a URL cannot cover a lost word; script, style and noscript text are not counted. `None` (not judged) for main content without words.
  - **Structural counts**: `h1-h6`, `li`, `img`, `tr`, `pre` in the converter's input against their Markdown syntax; a structure with at least `min_count` elements fires when over `max_lost_share` of them are missing. Left out of the source counts, because no converter can write them in Markdown: a heading, list item or code block in a link, a table cell or a code block; an image in a code block; a table row in a table cell or a code block. The Markdown side reads the syntax markdownify writes (`STRUCTURES`, `_markdown_counts`): ATX headings (also after list or quote markers), bulleted or numbered list items, `![`, table rows other than the delimiter, fenced code blocks (backticks or tildes, longer fences closing); quote markers (`>`) are read through; inside a code block everything is code.
- **`dom.py`**: `parse_fragment(html)` (the serialised main content under one `<div>`; parsers stay in `dom.py`) and `visible_strings(element)`, which `visible_text` now joins.
- **`extract.py`**: `Extractor.loss` (last field), called on the converter's input and the final Markdown after post-processing; its diagnostics follow `image_download_failed`. `_no_content` is gone. `DEFAULT_EXTRACTOR` has `DEFAULT_LOSS_DETECTOR`.
- **`convert.py`**: `_ImagesKept`, a `MarkdownConverter` whose `convert_img` ignores markdownify's `_inline` mark (its stub omits `convert_img`, which its README documents overriding: one `ty: ignore`).
- **`--help`**: a `suspected_loss` row in the diagnostics table (harvested; what the detail lists, with the format above).
- **Fixtures** (hand-reduced from the snapshots): `form-content-loss/apexsql-aspnet-form.html`, `trailing-section-loss/pgdiff-whats-new.html`, `list-loss/devart-link-list.html`. `form-content-loss` added to `corpus/README.md`'s vocabulary.
- **Bench**: `Extraction.reported` (bench model) and `Outcome.reported`: an `ExtractorSubject` records its pipeline's diagnostics as `code: detail` in `results.json`, never scored (the `diagnostic*` keys need webharvest's whole flow, ticket 33); other subjects' records keep their shape. `ANY_LOSS = LossDetector(1.0, 1, 0.0)` and `scope-markdownify-any-loss`, built with `replace(EXTRACTOR_WITHOUT_PREPASS, loss=ANY_LOSS)`, as C31 (`+pp@static`) and C32 (`+pp@rendered`): it reports every signal below perfect, so the margins are in `results.json` and `verify` sees them move. A `scope-*` config's `command` ends with the detector's repr. `RESULTS.md` gains a "Loss detector" section (every report per config; "nothing" for a config that reported nothing). `bench/README.md` says so.
- **`architecture.md`**: the pipeline paragraph and the module map (`loss.py`, `dom.py`).

### Calibration

Re-measured, not reused from 06 §8 (whose C26 ≥ 0.86 and pricing 0.77 came from the prototype's text round-trip). Probes from the session scratchpad over every snapshot with each converter, through the pipeline with the pre-pass (`loss_probe*.py`, `heading_ctx.py`, `img_ctx.py`, `residuals.py`, `li_gap.py`), then the bench itself.

- **markdownify, the default pipeline (C26, C28)**: coverage 0.99 or more on every page with words (pricing 0.994, SCO switches 0.998, the rest 1.0); the residue is words the converter glues together (`[DownloadGet]`, word fragments), not loss. Count losses after the fixes: at most 2 of 123 and 2 of 141 list items (Altova, empty `<li>`), 1 of 23 (pyrseas, an empty share item). Before them: pricing `h1-h6 10→2` and `img 4→1`, KB `img 13→1`, and, under the threshold, SCO rendered `li 95→65` (30 `<li>` of a highlighter's `<ol>` inside a `<pre>`, now left out).
- **Real losses the detector hits on the corpus** (C8/C16/C19/C22 htmd, C27/C29 xberg), each checked in the output: xberg drops navigation lists (pgmig ×4 `li N→0`), alt-less images (`img 9→2`, `10→3`, `8→1`), most of Altova (coverage 0.64 and 0.87), Percona's `<ol>` (`li 60→2`, 0.89) and ApexSQL's `<form>` (empty Markdown, `no_content`); htmd writes `<pre>` as paragraphs (`pre 27→0`, `5→0`, `14→0`) and tables as loose lines (`tr 97→0`, `127→0`), and without the pre-pass drops Altova's lazy images (`img 206→30`). Lost shares there: two thirds or more; coverage 0.89 or less.
- **Thresholds**: 06 §8's count rule kept (3 or more elements, over half lost). Coverage 0.9: markdownify's minimum is 0.99, the real text losses 0.89 and below; smaller text losses come with a structural one.
- A bug found by reading the hits: list items, rows and fences in a Markdown quote (`> * item`) were not counted, which made htmd and xberg fire on Devart (`li 11→5`, its `<blockquote>` note). Fixed and tested before the re-baseline.

### Acceptance criterion (06 §8)

- **No `suspected_loss` on corpus pages without real loss**: C26 and C28 report none on any case ("Loss detector" in `RESULTS.md`). C26 reports one `no_content`, on `xsql-helpstudio-iframe`, whose main content has no text (a frame page; a discovery case), as before this ticket.
- **A hit on a reduced fixture of each loss seen** (`TestLossesSeen`, values counted by hand in the tests' comments): xberg's `<form>` → `no_content`; the omitted trailing section → `text coverage 0.50; h1-h6 5→2; li 8→3`; the dropped link list → `text coverage 0.73; li 5→0`.
- **C26's two false positives**: resolved, the headings by leaving out what Markdown cannot hold, the images by the converter fix.

### Choices the ticket left open

- Calibration through what the pipeline reports plus one any-loss variant, rather than a separate measurement function: the variant exposes the values below threshold through the stage's own interface.
- Coverage counts occurrences, not distinct words, and is floored so `0.899` never reads as `0.90`.
- Empty Markdown gives `no_content` only, without `suspected_loss`.
- The quote and code-block readings above; setext headings and indented code are not read (markdownify writes neither).

### Known limits

- A structure that loses less than half is not reported (xberg: pricing `li 9→5`, SQL Compare `li 31→24`).
- The counts read markdownify's syntax: another converter is judged by it (the bench's htmd and xberg rows show where that is fair).
- Words a converter glues together count as lost; empty `<li>` count as list items.

### `bench verify`

Re-baselined (`bench run`, then `verify`: up to date). Against the committed `results.json`: corpus fingerprint unchanged; **no assertion outcome moved**; 4 outputs changed, pricing and KB in C26 and C30 (the images now written); the `command` of the 10 configs built on webharvest's pipeline (`Markdownify(heading_style='atx')` without `keep_inline_images_in`, and `→ LossDetector(…)` last); 209 records of the 9 `ExtractorSubject` configs gain `reported`; 2 configs and 45 records added (C31, C32). `timings.json` regenerated as usual.

### Verification

- `./scripts/format.sh --quiet`, `./scripts/lint.sh --all` (module map included): clean.
- `./scripts/test.sh`: 762 passed, coverage of `src/webharvest` 100 % (the gate stays at 96 %: no gain to ratchet).
- **TDD**: each behaviour red first, except the "what Markdown cannot hold" tests, whose exclusions came with the counts' slice (checked by mutation: with the exclusions removed, 4 of them fail; with the `<pre>` exclusion removed, its test fails), and the `harvest` test, which needed no change in `harvest`.
- **End-to-end probe** (not in the suite): the KB and pricing snapshots served on `127.0.0.1`, `webharvest page …`: exit 0, both `harvested` with no diagnostic, KB's Markdown links the 12 tip icons.

### Changes the ticket did not ask for

- `Markdownify` writes every image as an image; `keep_inline_images_in` removed (decided by the human).
- Headings, list items and code blocks in a link or a code block, and images and rows in a code block, are left out of the counts (06 §8 named only what a table cannot hold).
- `dom.parse_fragment` and `dom.visible_strings`.
- `Outcome.reported` / `Extraction.reported` in the bench, and the "Loss detector" section of `RESULTS.md`.
- The `scope-*` configs' `command` names the loss detector.
- `form-content-loss` added to the corpus pattern vocabulary.
- Comments in [06](06-extraction-strategy.md), [27](27-body-images.md), [33](33-webharvest-bench-subject.md) and [38](38-skill-for-page.md).

### For later tickets

- **33 (bench subject)**: `WebharvestSubject` reports scored `diagnostics`; `ExtractorSubject`'s `reported` stays unscored. The corpus has no page where markdownify loses content, so a `diagnostics: [suspected_loss]` assertion needs a new case; comment there.
- **38 (skill)**: what an agent does with `suspected_loss`; comment there.

## Comments

**2026-12-16, from [ticket 25](25-port-prepass.md).** `DEFAULT_EXTRACTOR` now has `PREPASS_STEPS`. In the bench, a config's subject is built **without** the pre-pass, and `Config(…, prepass=True)` adds it (`with_prepass`). Build the calibration variants from `EXTRACTOR_WITHOUT_PREPASS` in `bench/configs.py` (`replace(EXTRACTOR_WITHOUT_PREPASS, loss=…)`), as the `scope-*` ones are. A variant of `DEFAULT_EXTRACTOR` run with `prepass=False` would still run the pre-pass under an id without `+pp`. 06 §8's coverage probes ran on the prototype's text round-trip. The in-DOM pipeline differs from it in URLs only, except Altova's footer, which has one extra empty list bullet (ticket 25's Answer), so re-measure rather than reuse those numbers.

**2026-12-17, from [ticket 27](27-body-images.md).** The body-image stage runs before the converter, so the detector's two inputs both carry the localised images: the converter's input has `<img src="<slug>.images/NN-…" title="<original URL>">` for a saved image, and the final Markdown `![alt](<slug>.images/NN-… "<original URL>")`; a web image not downloaded keeps its absolute URL in both. The `img` count is unaffected by the paths. Two things to weigh in the count: markdownify writes an image as its alt inside a heading, or inside a table cell when the image is not the cell's direct child (`keep_inline_images_in=("td", "th")`), which is behind C26's ApexSQL KB `img` false positive: probed on its snapshot (`apex_probe.py`, 27's session scratchpad), its 13 main-content images all sit in a `<div>` inside a table cell, and the Markdown keeps 1; and `extract` lists `image_download_failed` before `no_content`, so the detector's diagnostics should follow the image stage's.

**2026-12-17, after the resolution.** The human accepted every change listed under "Changes the ticket did not ask for". The fragility of the Markdown-side counter (known limit "the counts read markdownify's syntax") now has a revisit trigger in the map's fog ("Markdown syntax in the loss detector"); a new dependency for a CommonMark parser is acceptable.

**2026-12-17, after a code review.** A two-axis review (standards, spec) of the five commits found a false positive and an overcount, both reproduced, and was fixed in `31be1aa`, `f47a9cf` and `4d3315d`. The counter now reads several list, quote or definition (`:`) markers on one line: markdownify writes `1. ```` for a `<pre>` that is an item's first child, which made the counter swap code and Markdown from there (`h1-h6 4→0; li 5→1` with nothing lost). It also leaves out empty `<li>` and empty `<pre>`, which markdownify does not write: the known limit "empty `<li>` count as list items" is gone. Text that would open a block where a line starts (`2019. A year`, `# of users`, `> x`) was written as is, so readers and the counter took it for a list, heading or quote; the converter now escapes it (`_FaithfulConverter`, was `_ImagesKept`; the human chose escaping in the converter over `escape_misc` and over a known limit). The detector's "signals" are now **loss checks** (`CONTEXT.md`; `--help` says "detail lists the failed checks"), as the human chose, because "signal" belongs to escalation. The bench's `reported` is now `pipeline_diagnostics`. Tests: the `<form>` fixture now matters, and the new `table-dropped/apexsql-kb-switch-table.html` gives `tr 3→0` at text coverage 1. In `bench verify`, no assertion moved, and C31 reports nothing for markdownify on the corpus. The review's `<noscript>` image finding was not a bug: markdownify writes those images.
