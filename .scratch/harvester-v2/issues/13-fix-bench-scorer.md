# Fix the bench scorer

Type: task (AFK after the decisions below)
Status: resolved
Blocked by: 16
Label: wayfinder:task

## Question

The code review of the benchmark commits (`6d1d13e..d055a78`, 2026-12-11) found places where `bench/scoring.py` does not implement the matching rules of `corpus/README.md`, or implements them wrongly. Fix them so the numbers that feed [Choose the extraction strategy](06-extraction-strategy.md) are measured by a correct scorer.

Read first: `.scratch/harvester-v2/map.md`, [Run the extractor benchmark](05-run-benchmark.md) (Plan and Answer), `corpus/README.md` (the rules, the owner of this topic), `bench/README.md`, and the answer of [Should `bench/` have unit tests?](16-bench-unit-tests.md) for how to test.

**Every finding below is a review claim, not a verified fact.** Reproduce each one with a failing test (or a short probe if ticket 16 says no test) before fixing it; drop any that does not reproduce and say so in the Answer. Line numbers are as of commit `d055a78`.

### Findings (change numbers)

1. **Markers on the label's line never split** (`_markers_after`, ~`scoring.py:417-437`). `_visible()` (via `plain()`) has already collapsed whitespace, so `re.split(r"\s{2,}|\t", rest)` never splits. Probe: a line `Data compare  ✓  ✗` with two columns scores "got other, want yes". Contradicts the README ("the markers after the label, on its line…").
2. **A marker written as a list item stops the reading** (same function, the `_marker(line) == "other"` break). `- ✓` on the following lines is `other`; reading stops and the remaining cells are padded with `""`, which then read as `no`. Decide whether a leading list bullet is stripped before classifying.
3. **`unchecked.svg` reads as yes** (`YES_IMAGE`, `scoring.py:37`, used in `_marker` ~`:306`). Substring match, checked before `NO_IMAGE`: `unchecked.svg`, `no-check.png` → yes. Negative words must win, or match on word boundaries.
4. **Link text compared with emphasis** (`_links`, ~`scoring.py:120-139`). `[**Scripts Folder**](…)` fails `text: "Scripts Folder"` ("href found with another text"). Use the same visible-text normalisation as `_visible` on both sides.
5. **Image alt not normalised like link text** (`_images`, ~`scoring.py:100-117`): `found` uses `plain(alt)` but the wanted `alt` is compared raw. Normalise both sides the same way.
6. **Regex gaps.**
   - `FENCE` (`scoring.py:32`, `^ {0,3}`) misses fences indented 4+ spaces inside list items.
   - `IMAGE` / `LINK` (`scoring.py:24-28`) stop at the first `)`: `![](…/a_(1).png)` → "no image with that src". Support balanced parentheses (CommonMark allows one level) or `<…>` destinations.
7. **Code-block language compared by first word** (`_code_blocks`, `info.split()[0]`). The README says "the fence's info string must be `lang`". Either compare the whole info string or change the README to "the first word of the info string" (a rule change: see decisions).
8. **`n/a` is inconsistent for metadata** (`_metadata`, ~`scoring.py:191-202`). The README/plan rule: "a key the subject can't produce gives n/a, never fail". Today `n/a` only when `extraction.metadata is None`; trafilatura, defuddle, Readability and Jina report a metadata dict without `date_modified` (Jina also without `author`), so those score `fail`. Needs a way for an extractor to declare which fields it can produce (e.g. a set on the `Extractor`, or `metadata` keys present with `None` vs absent). Keep `fail` for "can produce, got it wrong or empty".

### Findings (documentation and structure)

9. **The "column names may sit in a row above" rule is undocumented.** Ticket 05's Answer says it was documented in `corpus/README.md`; it was not (implemented in `_cells_by_headers`, ~`scoring.py:374-388`). Document it in `corpus/README.md`, the owner. Don't edit ticket 05.
10. **`scoring.py` is 490 lines with two responsibilities**: the `expect` keys, and the matrix-row parser (`_visible` … `_rows`). Split the row parser into its own module (e.g. `bench/rows.py`), per AGENTS.md ("If a file already has more than one clear responsibility, create a new module") and `docs/contributors/python-code-guidelines.md`.

### Decisions for the human (ask at the start of the session)

- **Marker sets beyond the README.** `YES_WORDS`/`NO_WORDS` (`scoring.py:35-36`) add `included`, ☑, ✅, ✕, ❌, `false`, `none` and the en dash, compared case-insensitively; ticket 05 asked to implement the README "exactly". Agent's recommendation: keep them and document them in `corpus/README.md` (they are real markers on real pages), unless one of them causes a false pass.
- **`images` "in place".** The README defines the `images` key as an image with that absolute src "in place"; `_images` ignores position. Options: drop "in place" from the README; or define it (e.g. "after the text of the preceding `contains` item") and implement it. Agent's recommendation: drop it from the README for now; position belongs to the extraction-loss detector of v2.
- **Code-block language** (finding 7): whole info string or first word. Agent's recommendation: first word, documented (CommonMark treats the first word as the language).

## Done when

- Each finding is fixed (or dropped as not reproducible) with a test per ticket 16's rule; `./scripts/format.sh --quiet`, `./scripts/lint.sh` and `./scripts/test.sh` pass.
- `corpus/README.md` documents every rule the scorer applies, including the decisions above.
- Targeted checks only: `uv run python -m bench run --case ID --config ID` (writes nothing). **Do not regenerate `bench/results/` or `RESULTS.md` here**; that is [Regenerate the bench results and correct the write-up](15-regenerate-bench-results.md). `bench verify` is expected to fail until then.
- The Answer lists, per finding, fixed / dropped, and which cases or configs are expected to change score (from targeted runs), as input for ticket 15.
- One commit, `fix(bench): …`, or one per finding group if that reads better.

## Out of scope

Pre-pass and runner issues ([Harden the bench pre-pass and runner](14-harden-bench-prepass-runner.md)); the write-up's numbers (ticket 15).

## Answer

Done on 2026-12-11. The rules live in [`corpus/README.md`, "`expect` keys and matching rules"](../../../corpus/README.md#expect-keys-and-matching-rules); tests per [ticket 16](16-bench-unit-tests.md)'s bar.

**Decisions taken with the human:**

- **Marker sets:** kept and documented. `☑ ✅ included` / `✕ ❌ false none –` join the README lists; marker words are compared case-insensitively, and a cell is a marker only if it holds nothing else.
- **`images` "in place":** dropped from the README; the image may be anywhere in the body. Position belongs to v2's extraction-loss detector.
- **Code-block language:** the first word of the info string, case-sensitive, documented (CommonMark's reading).
- **Finding 8's mechanism:** a field absent from the extractor's `metadata` dict is `n/a`; a field present but empty or wrong is `fail`. The adapters already emit only the fields they can produce, so none changed. The rule is documented in `Extraction.metadata`'s docstring and in `corpus/README.md`.
- **Finding 10's layout:** three modules instead of two, to avoid an import cycle (the row parser and the link scorer share the Markdown helpers):
  - `bench/markdown.py`: plain and visible text, image/link/fence syntax;
  - `bench/rows.py`: the row parser, public `read_row(markdown, label, columns) -> RowReading` and `marker(cell)`;
  - `bench/scoring.py`: one function per key.

  Tests: `tests/test_bench_markdown.py`, `tests/test_bench_rows.py`, `tests/test_bench_scoring.py`.

**Findings.** Every one reproduced; none dropped.

| # | Outcome | Red test before the fix | Fix |
| - | ------- | ----------------------- | --- |
| 1 | fixed | `Data compare  ✓  ✗` read `('other', 'no')` | split the label's line on 2+ spaces or a tab _before_ `visible()` collapses it |
| 2 | fixed | `- ✓` lines read `('no', 'no', 'no', 'no')` (reading stopped, padding read as no) | a list bullet (`-`, `*`, `+`, `1.`) followed by a space is ignored on the following lines; `-` alone is still a no marker |
| 3 | fixed | `unchecked.svg`, `no-check.png`, `uncheck.png`, `cross-tick.png` read as yes | negative image words are checked first; `uncheck` added to them |
| 4 | fixed | `[**Scripts Folder**](#scripts)` and ``[`Scripts` *Folder*]`` failed `text: "Scripts Folder"` | link text compared as visible text on both sides |
| 5 | fixed | wanted alt `"lock_modes  table "` failed against `![lock\_modes\ntable]` | plain matching on the wanted alt too |
| 6 | fixed | `a_(1).png` (bare, titled, `<…>`, inside a link), `<a b.png>`, `Diff_(Unix)` hrefs, and a fence indented 4 spaces in a list item all failed | destinations accept `<…>` or one level of balanced parentheses (`images()`/`links()` return the destination of either form); fences may be indented any amount |
| 7 | fixed (README) | the code already compared the first word; the README said the whole info string | README changed per the decision; pass test (`sql title="setup.sql" {.numberLines}`) and fail tests (`SQL`, `postgresql`, `sql-template`, no info) |
| 8 | fixed | `metadata={"date_published": …}` scored `author` as `fail` | absent field → `n/a` |
| 9 | fixed | — | "column names may sit in a body row above the matched one; the nearest row naming every column wins, the header row last" documented, with a pass test and a fail test (names only in a row below) |
| 10 | fixed | — | split as above, checked by the moved tests and by the probe below (no outcome or detail changed) |

Out of the findings' scope, left as is: a single-underscore emphasis (`_x_`) is not removed by `visible()` (it would break `snake_case`). An image alt like `Not included` reads as `other`, because `not` is not a negative word.

Also documented in `corpus/README.md`, since the scorer applied them without the README saying so:

- the `n/a` rule;
- author matched by containment, dates by their `YYYY-MM-DD` prefix;
- autolinks count as links;
- visible text;
- which row comes first between a table row and a plain line;
- label-line prefixes;
- reading stops at the first line that is not a marker.

`bench/README.md` now links to the `n/a` rule instead of restating it.

**Score changes, as input for [ticket 15](15-regenerate-bench-results.md).**

- **Probe 1** (`PYTHONPATH=. uv run python rescore.py`, a throwaway script, not committed): it re-scored the cached Markdown in `.cache/bench/output/` (no extraction) for all 759 `results.json` entries. Before any change it reproduced the committed outcomes and details exactly, with every cache hash matching. After all fixes it reported **0 body assertion changes** (no outcome, no detail) in any config or case: findings 1–7 and 9–10 change no number on today's outputs.
- **Probe 2** (metadata, which the cache does not hold): it derived the metadata changes from `results.json` and the fields each adapter emits. **46 offline metadata assertions go from `fail` to `n/a`, none from `pass`:**
  - `date_modified` on `bytebase-state-vs-migration-blog`, `thebuild-gucs-lock-timeout` and `control-thebuild-retail-ddl`, for `harvest_web`, `trafilatura-2.3.1`, `trafilatura`, `trafilatura+pp`, `trafilatura-recall`, `trafilatura-recall+pp`, `defuddle`, `defuddle+pp`, `readability-turndown`, `readability-turndown+pp`, `readability-lxml-xberg` and `readability-lxml-xberg+pp` (all `@static`);
  - `date_published` on `planetscale-schemadiff-blog`, `bytebase-state-vs-migration-blog`, `thebuild-gucs-lock-timeout`, `postgresai-lock-timeout` and `control-thebuild-retail-ddl`, for both `readability-lxml-xberg` configs.
- **Jina ceiling** (`ceilings.json`): 8 `fail` → `n/a`. `author` on planetscale, bytebase, thebuild-gucs, postgresai and control-thebuild; `date_modified` on bytebase, thebuild-gucs and control-thebuild.
- The derived row (`scope-htmd+meta+pp`) and the configs without metadata are unchanged.

Targeted runs (`uv run python -m bench run --case ID --config ID`) confirmed both probes:

| Case / config | Committed | Now |
| ------------- | --------- | --- |
| `control-thebuild-retail-ddl` / `harvest_web@static` | 5/6 | 5/5 |
| `thebuild-gucs-lock-timeout` / `trafilatura@static` | 4/5 | 4/4 |
| `planetscale-schemadiff-blog` / `readability-lxml-xberg@static` | 2/6 | 2/5 |
| `bytebase-state-vs-migration-blog` / `defuddle@static` | 3/4 | 3/3 |
| `bytebase-state-vs-migration-blog` / `scope-htmd+meta+pp@static` | 4/4 | 4/4 |
| row cases `apexsql-diff-product-wayback` / `scope-htmd+pp`, `altova-databasespy-editions` / `defuddle`, `devart-sql-schemacompare-editions` / `markitdown+pp` | 4/6, 3/6, 6/6 | 4/6, 3/6, 6/6 |

Consequences for ticket 15's write-up:

- Body-only pass rates do not move.
- Metadata denominators shrink.
- `bench verify` fails until the results are regenerated.
- The "Scorer check" sentence of ticket 05 ("`control-thebuild-retail-ddl` fails only `date_modified`") no longer holds: harvest_web cannot produce `date_modified`, so that assertion is `n/a` and the control passes 5/5. The friction-log gap is still real, but it now shows as `n/a`, not as a failure. The same holds for `corpus/README.md`'s Inventory paragraph and `RESULTS.md`'s "Scorer validation"; ticket 15 rewords them.
