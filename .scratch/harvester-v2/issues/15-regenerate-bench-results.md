# Regenerate the bench results and correct the write-up

Type: task (AFK, network step opt-in)
Status: open
Blocked by: 13, 14
Label: wayfinder:task

## Question

After [Fix the bench scorer](13-fix-bench-scorer.md) and [Harden the bench pre-pass and runner](14-harden-bench-prepass-runner.md), regenerate the benchmark once and correct the statements in [Run the extractor benchmark](05-run-benchmark.md)'s Answer that the 2026-12-11 code review found wrong or that the fixes change. [Choose the extraction strategy](06-extraction-strategy.md) is blocked by this ticket: the strategy must be chosen on these numbers.

Read first: `.scratch/harvester-v2/map.md`, ticket 05 (Answer), the Answers of tickets 13 and 14 (expected score changes), `bench/README.md`.

### Steps

1. `uv run python -m bench run` (offline, about 35 s at the 05 run), then `uv run python -m bench verify` must pass. Commit `bench/results/results.json`, `timings.json` and `RESULTS.md`.
2. **The ceiling** (`ceilings.json`) was scored by the old scorer. Options, ask the human:
   - re-fetch live with `bench run --live` (network, Jina keyless and throttled; pages may have drifted since 2026-12-11);
   - or re-score the cached Jina Markdown in `.cache/bench/output/jina-reader@live/` without network. That needs a small re-score path, and the cache holds the body only: Jina's `Published Time` metadata is lost, so metadata assertions would become `n/a`.
3. **Compare old vs new** per config (body-only pass rate) and per pattern, and explain every change by a finding of 13/14. An unexplained change is a bug: stop and report it.
4. **Correct the write-up.** Ticket 05 is a dated record: do not rewrite its Answer. Append a `## Comments` entry to ticket 05 (dated) with the corrections, link it from this ticket's Answer, and update the map's Decisions-so-far line for 05 only if its gist changes. Statements to re-check against the new `RESULTS.md`:
   - "**+4 to +10 assertions**" with the pre-pass: readability-turndown gained +13 (72→85) at 05.
   - "**Jina 76/125 against 99/112**" mixes denominators: 125 includes 13 metadata assertions, while 05 compares body-only. Body-only, Jina was 72/112 (64 %) at 05. The per-case ceiling table in `RESULTS.md` has the same mismatch (e.g. bytebase 2/4 vs 1/1): fix `report.py` so the ceiling uses the same body-only basis.
   - "**the derived row passes 8/9 `metadata-date-modified`**" is the pattern bucket across all metadata keys, not 8 of 9 `date_modified` assertions. Report it per key.
   - "**PlanetScale's byline author**" is listed under "Assertions no static config passes", but `defuddle+pp@static` passes it.
   - "**every scorer rule documented in `corpus/README.md`**": true after ticket 13 (the "row above" rule was missing).
   - The pre-pass smoke-fixture claim: verified by ticket 14, or marked unverified.
   - Every number in the 05 Findings list (38 / 49 / 56 / 64 %, 80 / 81 / 71 / 71 / 57 / 44 %, 88 %, 16/21 → 21/21, 2/7 → 7/7, 10 of 13) that moved.
5. **Inputs for ticket 06.** If the ranking or the "measured candidate" (selector scope + htmd or markitdown after the pre-pass) changed, say so in ticket 06 as a `## Comments` entry, since 06's question quotes 05's numbers.

## Done when

`bench verify` passes on the committed results; `RESULTS.md` is regenerated; ticket 05 has a dated `## Comments` with the corrections; this ticket's Answer has the old → new table per config and the explanation of each change; the map's Decisions-so-far has a line for this ticket. One commit, `chore(bench): regenerate results after scorer and pre-pass fixes` (or `fix(bench)` if `report.py` changes).
