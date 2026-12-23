# Testing strategy

This repository follows a local-first testing strategy designed for fast feedback and safe changes by both humans and coding agents.

## Test tiers

- `unit`: Pure logic tests with no I/O.
- `cli`: Tests that call `webharvest.cli.main([...])` directly and check the returned exit code and the output captured with `capsys`. No runner. `cli.py` builds the real adapters, so a command that fetches is served by `pytest-httpserver` and writes to `tmp_path`; what it orchestrates is tested through `harvest` instead (see [Fakes and mocks](#fakes-and-mocks)).
- `integration`: Real adapters against local resources: a local HTTP server (see [Network tests](#network-tests)), the filesystem, subprocess extractors, the local Chrome.
- `network`: Live internet. Opt-in only.

## Markers

The tiers are pytest markers declared in `pytest.ini`. Each test has exactly one of them, and every file has one tier, declared once after the imports:

```python
pytestmark = pytest.mark.unit
```

Tests are grouped by the module they test and, within it, by topic. When a module's tests need two tiers, they are split by topic so that each file keeps one, whichever tier is the larger. The file is named after its topic (`test_dom_threads.py`, `test_output_slug.py`), never after its tier: only the marker sets the tier, never the name or the folder of a file. `tests/conftest.py` stops the run with a usage error that lists every test with no tier or with more than one (tested in `tests/test_conftest.py`).

## Layout of `tests/`

`tests/` mirrors `src/webharvest/`: flat while the package is flat, and a folder of the same name for each subpackage when one appears (`webharvest/extract/prepass.py` → `tests/extract/test_prepass.py`). There are no folders per tier.

- `tests/test_<module>.py` tests `src/webharvest/<module>.py`. CLI behaviour goes in `tests/test_cli.py`.
- `tests/test_<module>_<topic>.py` holds the tests of one topic of the same module that need another tier than the rest, such as `tests/test_dom_threads.py` (`integration`: it spawns a process, while `test_dom.py` is `unit`) or `tests/test_output_slug.py` (`unit`: slugs are pure, while `test_output.py` writes files).
- `tests/test_bench_<module>.py` tests `bench/<module>.py`.
- `tests/fakes.py`: in-memory fakes for the Protocol ports, which record their calls, such as `FakeFetcher`, for the clock (`FakeClock`) and for the bench's `Subject` (`EchoSubject`). Their own promises are tested in `tests/test_fakes.py`.
- `tests/helpers.py`: fixture loaders, value builders such as `Response`s, and the raw-socket helpers for network failures.
- `tests/fixtures/<pattern>/*.html`: minimal, hand-reduced HTML per failure pattern. Never full third-party pages.
- `tests/conftest.py` holds only the tier hook and shared fixtures, among them one per fake.

Run examples:

```bash
# default suite (what scripts/test.sh runs, without the coverage gate)
uv run pytest -m "not network"

# only CLI tests
uv run pytest -m cli

# one file, filtered by test name
uv run pytest tests/test_cli.py -k version
```

## Default local workflow

Use the script entrypoint from the repository root:

```bash
# unit, cli and integration tiers + coverage gate (default)
./scripts/test.sh

# only the network tier, without coverage
./scripts/test.sh --network   # same as RUN_NETWORK_TESTS=1 ./scripts/test.sh
```

## Network tests

- Opt-in only: `tests/conftest.py` skips `network` tests unless `RUN_NETWORK_TESTS=1`, and the default run excludes them (`-m "not network"`).
- They do not count towards coverage.
- Everything that can run offline must. HTTP behaviour (statuses, redirects, headers, slow responses) is tested against `pytest-httpserver`, a real local server independent of the HTTP client. Failures below HTTP use the raw-socket helpers in `tests/helpers.py`, whose docstrings say what each one provokes. A TLS failure is an `https://` request to the plain-HTTP `httpserver`, and a DNS failure a `.invalid` host, which RFC 6761 reserves so that it never resolves (verified online on 2026-12-16; offline the resolver fails differently, but it still fails as DNS **(unverified)**).
- A `network` test is only for what no local server can show, such as a real site's behaviour. Probes of real sites made while working on a ticket are recorded in its Answer instead.

## Fakes and mocks

- Code that uses a port is tested with that port's fake from `tests/fakes.py`, through its fixture in `tests/conftest.py`, named `fake_<port>`. A fake returns what the test programmed and records `calls`.
- Code that waits takes `sleep` and `monotonic`; its tests pass those of `fake_clock`, whose `sleep` advances `monotonic` without waiting.
- What happens to a page (fetch, gate, extraction, output, manifest) is tested through the `harvest` seam, with `fake_fetcher` and `tmp_path` (`tests/harvest/`, `integration` because it writes files): each file holds the tests of the module whose behaviour they exercise, such as the render in `tests/harvest/test_live.py`, and `tests/harvest/helpers.py` what they share. `harvest` takes no extractor (ticket 06, §10): a test that needs another one, such as a converter that fails, replaces `webharvest.harvest.content.DEFAULT_EXTRACTOR` with `monkeypatch`, built from a fake.
- A fake fails the test (`pytest.fail`) when it is asked for something nobody programmed, such as a URL `FakeFetcher` has no answer for. That is not an exception the code under test can catch.
- Never `unittest.mock` a port: use its fake. `monkeypatch` or `pytest-mock` only for what is not a port, such as an environment variable.
- The real adapter of a port is tested in `integration` against a real local resource.

## Headless browser tests

Tests that drive the local Chrome are `integration` tests and skip themselves, with a reason, when Chrome is missing. If together they take more than about 10 s, they move to their own opt-in `browser` tier.

## Tests for `bench/`

`bench/` scores extractors against `corpus/`. It is a dev tool with its own command, and running it is not part of the suite. Some of its modules have tests in the suite:

- **What gets tests:** a module whose output is a measurement, or a rule v2 will inherit: the scorer (`bench/scoring.py` and the modules split from it), and any prototype of a v2 stage that is not ported yet. Today none is: the pre-pass, the main content, the converter and the metadata reader are ported, their tests are `tests/test_prepass.py`, `tests/test_main_content.py`, `tests/test_convert.py` and `tests/test_metadata.py`, and the bench measures them through `ExtractorSubject`. What `SnapshotFetcher` answers for a URL nobody captured decides what a `discovery` case measures, and what `WebharvestSubject` reads back from `harvest`'s output is what `webharvest@replay` scores, so both have tests too (`tests/test_bench_replay.py`, `tests/test_bench_harvest.py`). The rest is plumbing (runner, the other subjects, converter adapters, corpus loading, report, configs, `__main__`); `bench verify` checks it end to end on today's snapshots.
- **The scorer's bar:** every `expect` key and matching rule in [`corpus/README.md`](../../corpus/README.md#expect-keys-and-matching-rules) has at least one test where it passes and one where it fails for the reason the rule describes. When a rule changes there, its tests change in the same commit. Every scorer bug fixed gets a regression test. Line coverage is not the bar: the scorer had 99 % when a review found rules it broke.
- **The prototypes' bar:** every transformation or rule (a pre-pass transformation, the main content's fallback, each metadata source) has at least one test where it applies and one negative test, markup that looks alike and must stay untouched. When a prototype is ported into `src/webharvest/`, its tests move with it as the port's first suite, adapted to the new interface, and the prototype is deleted: the benchmark then calls `webharvest`'s stage.
- **Plumbing**, `corpus/capture.py` included: a fixed bug gets a regression test when `bench verify` cannot catch it and the test needs no `subprocess` mock (a pure function, or a fake `Subject` with `tmp_path`). Otherwise the fix is checked with a probe whose command and result are recorded in the ticket's Answer. A refactor is checked by `bench verify`: the results must not change.
- **Tiers and coverage:** `bench/` tests take the tier of their I/O like any other test (`unit` for pure code, `integration` for the filesystem), live in `tests/test_bench_<module>.py`, and run in the default suite. Select them by file name (`uv run pytest tests/test_bench_*.py`); there is no `bench` marker. They do not count towards coverage, which measures `src/webharvest` only.

## Coverage policy

- `./scripts/test.sh` enforces coverage of `src/webharvest` with `--cov-fail-under=<threshold>`. The default tiers count; `network` does not.
- The threshold is `cov_threshold` in `scripts/test.sh`, not in `pytest.ini`.

Ratcheting policy:

1. Never lower the threshold.
2. Raise it in small steps (for example +1 or +2) after meaningful coverage gains.
3. When adding features, cover key branches before raising the threshold.

## Property-based tests

`hypothesis` is not a dependency. Add it when a concrete candidate appears, such as URL normalisation or loss detection.

## Pre-commit/prek enforcement

The hooks run the formatters and linters, not the test suite. Run `./scripts/test.sh` before considering a change done.
