# Regenerate the bench results and correct the write-up

Type: task (AFK, network step opt-in)
Status: resolved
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

## Answer

Done on 2026-12-11. The corrections to ticket 05 are in [its `## Comments`](05-run-benchmark.md#comments). Before the run, the committed `bench/results/*.json` and `RESULTS.md` were copied to the session scratchpad; every comparison below is between that copy and the new files.

**Decisions taken with the human:**

- **Step 2, the ceiling:** re-score the cached Jina Markdown offline, with a committed command, `uv run python -m bench rescore-ceiling` (`runner.rescore_live`, documented in `bench/README.md`). Before re-scoring, it checks each cached file against the `output_sha256` it was scored with. All 34 matched, so the bodies are exactly those fetched on 2026-12-11. `ceilings.json` keeps `fetched_on` and gains `rescored_on`. Jina's metadata is not in the cache, so it becomes `n/a`.
- **Scorer check verdict:** a `reproducible` case whose baseline fails nothing, but has a `metadata` field it cannot produce, reads "consistent: cannot produce metadata: …". Other `n/a` keys (diagnostics, discovery) do not count.
- **"Pre-pass effect" table:** left on all assertions. The 05 correction quotes body-only deltas from the Totals.

**Runs:**

- `uv run python -m bench run`: 34 s.
- `uv run python -m bench rescore-ceiling`.
- `uv run python -m bench verify`: passed twice, once after the run and once on the final state.
- No [ticket 17](17-bench-lxml-thread-crash.md) crash in the 3 full offline runs. That is 0 in 3, too few to say anything about the rate.

**`report.py` fixes**, each with a red test first in `tests/test_bench_report.py`:

- The ceiling compares body assertions on both sides. Red: Jina `1/2` against the local `2/2`, for one passing body assertion on each side.
- A new "Metadata by field" section gives pass/scored per config and field. Red: the section was missing.
- The scorer-check verdict above. Red: `**MISMATCH**: no failure`.
- The ceiling's intro says when the body was re-scored.

`rescore_live` has two tests in `tests/test_bench_runner.py`: it re-scores with the current rules (metadata `n/a`), and it refuses a cache that differs from the scored output. Both were red on import first.

**Old → new per config.** Body only is the 05 basis; "All" includes metadata.

| Code (old → new) | Config | Body only | All |
| ---------------- | ------ | --------- | --- |
| C1 | `harvest_web@static` | 42/112 → 42/112 | 51/125 → 51/122 |
| C2 | `trafilatura-2.3.1@static` | 55/112 → 55/112 | 64/125 → 64/122 |
| C3 | `trafilatura@static` | 63/112 → 63/112 | 72/125 → 72/122 |
| C4 | `trafilatura-recall@static` | 72/112 → 72/112 | 81/125 → 81/122 |
| C5 | `defuddle@static` | 80/112 → 80/112 | 89/125 → 89/122 |
| C6 | `readability-turndown@static` | 64/112 → 64/112 | 72/125 → 72/122 |
| C7 | `readability-lxml-xberg@static` | 49/112 → 49/112 | 49/125 → 49/117 |
| C8 | `scope-htmd@static` | 90/112 → 90/112 | 90/112 → 90/112 |
| C9 | `mdream-minimal@static` | 79/112 → 79/112 | 79/112 → 79/112 |
| C10 | `markitdown@static` | 91/112 → 91/112 | 91/112 → 91/112 |
| C11 | `trafilatura+pp@static` | 68/112 → 68/112 | 77/125 → 77/122 |
| C12 | `trafilatura-recall+pp@static` | 77/112 → 77/112 | 86/125 → 86/122 |
| C13 | `defuddle+pp@static` | 83/112 → 83/112 | 93/125 → 93/122 |
| C14 | `readability-turndown+pp@static` | 77/112 → 77/112 | 85/125 → 85/122 |
| C15 | `readability-lxml-xberg+pp@static` | 56/112 → 56/112 | 56/125 → 56/117 |
| C16 | `scope-htmd+pp@static` | 98/112 → 98/112 | 98/112 → 98/112 |
| C17 | `mdream-minimal+pp@static` | 84/112 → 84/112 | 84/112 → 84/112 |
| C18 | `markitdown+pp@static` | 99/112 → 99/112 | 99/112 → 99/112 |
| new C19 | `scope-htmd@rendered` | — → 18/21 | — → 18/21 |
| new C20 | `mdream-minimal@rendered` | — → 17/21 | — → 17/21 |
| new C21 | `defuddle@rendered` | — → 16/21 | — → 18/23 |
| C19 → C22 | `scope-htmd+pp@rendered` | 21/21 → 21/21 | 21/21 → 21/21 |
| C20 → C23 | `mdream-minimal+pp@rendered` | 20/21 → 20/21 | 20/21 → 20/21 |
| C21 → C24 | `defuddle+pp@rendered` | 19/21 → 19/21 | 21/23 → 21/23 |
| C22 → C25 | `scope-htmd+meta+pp@static` | 98/112 → 98/112 | 108/125 → 108/125 |
| ceiling | `jina-reader@live` | 72/112 → 72/112 | 76/125 → 72/112 |

**Every change explained.** A throwaway script (`compare.py`, scratchpad) compared every assertion of every (case, config) pair present before and after.

- **Body:** 0 outcome or detail changes in all 22 old configs. This matches ticket 13 (probe 1) and ticket 14 ("no number moves").
- **Metadata:** 46 `fail` → `n/a`, and nothing else. This is exactly ticket 13's probe 2 set, checked as sets:
  - `date_modified` on bytebase, thebuild-gucs and control-thebuild for the 12 configs it lists (36);
  - `date_published` on 5 cases for both `readability-lxml-xberg` configs (10).

  The "All" denominators shrink by 3 or 8 accordingly.
- **Other fields:** one, `devart-sql-schemacompare-ordering` / `scope-htmd+pp@rendered`. Its output is 2994 → 2993 chars with a new hash: the false `Add licenses ✗` is gone, as ticket 14 reported.
- **Corpus fingerprint and config descriptions:** unchanged.
- **New configs:** they match ticket 14's targeted runs. On the 6 HAR cases, static → rendered reads 13 → 18/21, 13 → 17/21 and 14 → 18/23.
- **Per pattern:** only denominators moved, and only in the patterns of the 5 cases with changed metadata (`metadata-date-modified`, `metadata-byline-author`, `nextjs-ssr`, `strict-csp`, `heading-anchor-rewritten`, `code-lang-lost`, `image-dropped`). No numerator moved.
- **Ceiling:** body 72/112 unchanged. All 13 metadata assertions are now `n/a`: 8 by ticket 13's rule (`author` on 5 cases, `date_modified` on 3), and 5 `date_published` lost with the cache (4 of them had passed). Per case, the comparison is now like with like: bytebase was 2/4 vs 1/1, and is now 1/1 vs 1/1.
- **Scorer validation:**
  - `control-thebuild-retail-ddl` 5/6 → 5/5, consistent.
  - `bytebase-state-vs-migration-blog` 3/4 → 3/3 and `thebuild-gucs-lock-timeout` 4/5 → 4/4. Their only failure was `date_modified`, now `n/a` (ticket 13 predicted this for the control only). They read "consistent: cannot produce metadata: date_modified" after the verdict fix.

**Write-up:**

- Ticket 05's `## Comments` re-checks each statement in step 4 against the new `RESULTS.md`.
- `corpus/README.md`'s Inventory paragraph is reworded, as ticket 13 asked.
- The map's line for 05 changes only in the Jina figure: 72/112 body-only instead of 76/125.
- **[Ticket 06](06-extraction-strategy.md) gets no comment.** Its question quotes none of 05's numbers, and neither the static ranking nor the measured candidate changed: a selector scope plus htmd or markitdown after the pre-pass, 88 %. One new fact for 06, recorded in 05's comment: the rendered DOM alone (`scope-htmd@rendered`) already passes `js-rendered` 7/7, without the pre-pass.

## Comments

**2026-12-11, "Pre-pass effect" and "Headless input" switched to body-only.** This reverses the Answer's decision to leave the "Pre-pass effect" table on all assertions. The reason: both tables are what [ticket 06](06-extraction-strategy.md) reads to decide whether the pre-pass pays off and when to escalate to the rendered DOM, and with metadata counted they mix in effects that are not body gains. The pre-pass also changes the HTML defuddle reads its metadata from. Denominators also differed by how much metadata a config produces (122, 117 or 112), so percentages were not comparable across rows or with the Totals. Effects on metadata stay visible in "Metadata by field".

- `report.py`: both tables count body assertions only, and their intros say so; tests in `tests/test_bench_report.py`. Only `RESULTS.md` was regenerated (`bench report`). `results.json` is unchanged and `bench verify` passes.
- Every row of both tables now matches the Totals' **Body only** column. Rows that changed:

  | Table | Config | All assertions | Body only |
  | --- | --- | --- | --- |
  | Pre-pass effect | `trafilatura@static` | 72 → 77/122, +5 | 63 → 68/112, +5 |
  | Pre-pass effect | `trafilatura-recall@static` | 81 → 86/122, +5 | 72 → 77/112, +5 |
  | Pre-pass effect | `defuddle@static` | 89 → 93/122, **+4** | 80 → 83/112, **+3** |
  | Pre-pass effect | `readability-turndown@static` | 72 → 85/122, +13 | 64 → 77/112, +13 |
  | Pre-pass effect | `readability-lxml-xberg@static` | 49 → 56/117, +7 | 49 → 56/112, +7 |
  | Pre-pass effect | `defuddle@rendered` | 18 → 21/23, +3 | 16 → 19/21, +3 |
  | Headless input | `defuddle@rendered` | 14 → 18/23, **+4** | 13 → 16/21, **+3** |
  | Headless input | `defuddle+pp@rendered` | 18 → 21/23, +3 | 16 → 19/21, +3 |

- Only defuddle's Δ moved, by 1 in each table, both times a `date_published`. The pre-pass range is now +3 to +13 in the table itself, as 05's comment already quoted from the Totals. On the 6 HAR cases, rendering gains +5, +4 and +3 for htmd, mdream and defuddle without the pre-pass, and +5, +4, +3 with it.
