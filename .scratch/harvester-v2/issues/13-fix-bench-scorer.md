# Fix the bench scorer

Type: task (AFK after the decisions below)
Status: open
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
