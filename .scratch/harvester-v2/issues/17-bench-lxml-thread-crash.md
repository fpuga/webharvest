# Diagnose the intermittent lxml crash in bench runs

Type: task (diagnosis, AFK)
Status: open
Blocked by: 14
Label: wayfinder:task

## Question

While working on [Harden the bench pre-pass and runner](14-harden-bench-prepass-runner.md) (2026-12-11), a filtered `bench run` aborted twice in the middle of the thread pool with a native crash. Find out why and fix it, so that a full `bench run` or `bench verify` cannot abort on its own. Use `/diagnosing-bugs`.

Read first: `.scratch/harvester-v2/map.md`, the Answer of ticket 14 (section "Found on the way"), `bench/runner.py` (`run` uses a `ThreadPoolExecutor`, `--jobs` 8 on this machine), `bench/prepass.py` and `bench/extractors/rust.py` (module-level `UTF8_PARSER`, shared by every thread).

**What was observed** (CPython 3.14.2 with the GIL, lxml 6.2.1):

- Command: `uv run python -m bench run` with the 12 `+pp` configs on 5 cases (`apexsql-diff-product-wayback`, `redgate-sql-compare-product`, `devart-sql-schemacompare-ordering`, `enterprisecraftsmanship-state-vs-migration`, `xsql-helpstudio-iframe`).
- glibc aborted with `munmap_chunk(): invalid pointer` once, and with `double free or corruption (out)` once. With `PYTHONFAULTHANDLER=1`, the second abort showed three pool threads in lxml at the time:
  - `prepass` → `lxml.html.document_fromstring(..., parser=UTF8_PARSER)`, the crashing thread;
  - readability-lxml → `document_fromstring` with its own module-level parser;
  - `htmldate.find_date` (from `trafilatura.extract_metadata` in the derived config) → `text_content`.
- Rates, one fresh process per run: 2 crashes in 49 runs with ticket 14's pre-pass, and 0 in 30 runs at commit `f33cf52`. That is too few to tell the two apart.
- Not reproduced in two narrower stress tests:
  - `prepass()` alone on 20 pages, 8 threads, 5 × 100 calls;
  - the in-process extractors (trafilatura, readability-lxml + xberg, markitdown, with and without the pre-pass) on every static snapshot, 8 threads, 4 × 304 tasks.
  - Nor in 45 rounds of `runner.run()` in 3 processes. The crashes may need a fresh process: concurrent first imports or first use.

**Hypotheses to test** (none verified):

1. An `lxml.html.HTMLParser` created in the main thread and shared by every worker thread. lxml documents parsers as not safe to share between threads.
2. Concurrent first use or import of lxml-based libraries (htmldate, readability) in a fresh process.
3. A bug in one library's C extension, unrelated to sharing.

A fix is credible only against a measured rate: for example, a reproducer that crashes in most runs, or several hundred runs per variant. Candidate fixes: one parser per thread (`threading.local`) or per call, a process pool, or serialising in-process lxml work.

## Done when

- The cause is identified, or the hypotheses that were ruled out are recorded with their numbers.
- The fix, if any, is checked with the same reproducer, and `bench/README.md` says how runs are parallelised if that changes.
- No `bench/results/` regeneration here; that belongs to [ticket 15](15-regenerate-bench-results.md).
