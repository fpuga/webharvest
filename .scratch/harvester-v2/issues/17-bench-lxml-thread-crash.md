# Diagnose the intermittent lxml crash in bench runs

Type: task (diagnosis, AFK)
Status: resolved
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

## Answer

Resolved 2026-12-12 (CPython 3.14.2 with the GIL, lxml 6.2.1, libxml2 2.14.6, 16 CPUs).

**Cause: a thread inherits another thread's libxml2 string dictionary through a shared parser.** lxml gives every thread its own libxml2 dictionary (the interned tag and attribute names) the first time that thread parses. When the thread has none yet, `_ParserDictionaryContext._getThreadDict` adopts the dictionary already attached to the parser context it is parsing with (`lxml/parser.pxi`, lines 108–122, reached from `initParserDict(pctxt)` in `_BaseParser._parseDoc` and its siblings). A parser shared between threads keeps the dictionary of the last thread that used it. So a pool thread whose *first* parse goes through a shared parser takes over another thread's dictionary, the two threads intern names into it concurrently, and libxml2 dictionaries are not thread-safe: heap corruption, then glibc's `munmap_chunk(): invalid pointer`, `double free or corruption`, `free(): invalid pointer`, or a segfault, in whatever lxml call allocates next. The parse itself is not the race: lxml serialises a shared parser with a lock. lxml's own `HTMLParser` docstring says sharing a parser "is not harmful" (line 1646), which this contradicts. In the benchmark, the shared parsers are `UTF8_PARSER` in `bench/prepass.py` and `bench/extractors/rust.py`, readability-lxml's module parser, and trafilatura's. Only first uses matter, which is why a fresh process was needed and long-running processes never crashed.

**Hypotheses, one at a time** (each run is a fresh process):

| Probe | Runs | Crashes |
| ----- | ---- | ------- |
| The ticket's filtered `bench run` (12 `+pp` configs × 5 cases, `--jobs 8`), before the fix | 100 | 1 (`munmap_chunk()` in `prepass` → `document_fromstring`) |
| In-process harness: pre-pass + readability-lxml/xberg + htmldate + `trafilatura.extract_metadata` on the 5 pages, 8 threads, 1 round | 400 | 2 |
| Same plus in-process trafilatura, 3 rounds | 200 | 1 |
| Minimal reproducer below, `shared` | 50 + 100 | 49 + 100 (one more hung at 800 % CPU, killed) |
| Minimal reproducer, `local` | 100 | 0 |
| Minimal reproducer, `warm` (the fix's pattern) | 200 | 0 |

The harness crashes were in the pre-pass's parse and in `lxml_html_clean`'s `deepcopy` under readability, not only in our parser: consistent with a corrupted dictionary, not with one library's bug.

1. **A parser shared by every thread: confirmed, with a sharper mechanism.** Sharing is harmless once each thread has its own dictionary; it is the first parse through a shared parser that hands a thread a foreign dictionary. In the minimal reproducer, every thread does all its later parsing with its own parser; only the first parse differs between `shared` (100/100 crash) and `local` (0/100).
2. **Concurrent first import: ruled out as the cause.** The minimal reproducer imports everything before starting the threads and still crashes 100/100.
3. **A bug in one library's C extension, unrelated to sharing: ruled out.** The minimal reproducer uses lxml only; switching the first parser alone turns 100/100 into 0/100. Whether lxml considers this a bug is **(unverified)**: a web search found older mailing-list threads about per-thread dictionaries freed from the wrong thread, not this pattern.

Minimal reproducer (`uv run python repro.py shared|local|warm`; `shared` aborts in practically every run):

```python
import sys, threading
from lxml import html

first = sys.argv[1]
SHARED = html.HTMLParser(encoding="utf-8")
html.document_fromstring(b"<p>main</p>", parser=SHARED)
start = threading.Barrier(8)


def work(n):
    start.wait()
    if first == "warm":
        html.document_fromstring(b"<p>claim</p>", parser=html.HTMLParser())
    parser = (
        SHARED if first in ("shared", "warm") else html.HTMLParser(encoding="utf-8")
    )
    html.document_fromstring(b"<p>first</p>", parser=parser)
    own = html.HTMLParser(encoding="utf-8")
    for i in range(300):
        tags = "".join(
            f"<x{n}a{i}b{j} data-{n}-{i}-{j}='v'>t</x{n}a{i}b{j}>" for j in range(30)
        )
        html.document_fromstring(f"<div>{tags}</div>".encode(), parser=own)


threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
[t.start() for t in threads]
[t.join() for t in threads]
```

**Fix.** `bench/runner.py`'s thread pool gets an `initializer`, `_own_lxml_dictionary`, that makes each worker thread's first parse go through a fresh `HTMLParser`, so the thread claims a new dictionary before any shared parser runs. It covers the third-party parsers too, which a per-thread parser in `bench/prepass.py` would not. The parsers in `prepass.py` and `rust.py` stay module-level: with the initializer, sharing them is safe. Runs are still parallelised the same way, a thread pool of `--jobs` workers, so `bench/README.md` is unchanged.

**Checks.**

- Regression test `TestThreadPool` in `tests/test_bench_runner.py` (integration): `runner.run` with 8 jobs and a fake extractor whose first parse uses a module-level parser, in a spawned child process, because the failure is a native abort. Without the initializer it fails in 5/5 runs (child exit `-11`), and 5/5 again after the final refactor (`-6` ×4, `-11`); with it, 20/20 pass in about 0.3 s. The seam is right: it is the real pool, with the thread's first parse through a shared parser.
- The ticket's filtered `bench run`, fresh process per run, 4 in parallel: **0 crashes in 400 runs** with the fix (1 in 100 before).
- Full `uv run python -m bench run` (34 s, `--jobs 8`): `bench/results/results.json` unchanged; `timings.json` and `RESULTS.md` only moved in their runtimes and were restored, since this ticket does not regenerate results. `uv run python -m bench verify`: "results.json is up to date".
- `./scripts/lint.sh` clean, `./scripts/test.sh` 198 passed, coverage 100 %.

**For later tickets.**

- The pre-pass port into `src/webharvest/`: if v2 parses with lxml from more than one thread, the same rule applies. Either no parser shared between threads, or each worker claims its own dictionary first (as here). Noted in the map's fog.
- Upstream candidate for [Upstream triage](07-upstream-triage.md): lxml's docstring says sharing a parser between threads is harmless; the reproducer above shows it is not on a thread's first parse. Not an extractor failure, so triage decides whether it belongs in this effort.

**Changes the ticket did not ask for:** `runner.run()` takes a `run_task` argument (default `run_one`) so the test can point the real pool at temporary directories; a fifth parameter for the two directories would break ruff's `PLR0913`.
