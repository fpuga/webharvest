# Testing strategy

This repository follows a local-first testing strategy designed for fast feedback and safe changes by both humans and coding agents.

## Test tiers

- `unit`: Pure logic tests with no I/O.
- `cli`: Tests that call `webharvest.cli.main([...])` directly and check the returned exit code and the output captured with `capsys`. No runner.
- `integration`: Real adapters against local resources: a local `ThreadingHTTPServer` on `127.0.0.1:0`, the filesystem, subprocess extractors, the local Chrome.
- `network`: Live internet. Opt-in only.

## Markers

The tiers are pytest markers declared in `pytest.ini`. Each test has exactly one of them. A file whose tests share a tier declares it once, after the imports:

```python
pytestmark = pytest.mark.unit
```

A file that mixes tiers marks each test instead. Neither the name nor the folder of a file sets its tier. `tests/conftest.py` stops the run with a usage error that lists every test with no tier or with more than one (tested in `tests/test_conftest.py`).

## Layout of `tests/`

The layout is flat while the package is flat:

- `tests/test_<module>.py` tests `src/webharvest/<module>.py`. CLI behaviour goes in `tests/test_cli.py`.
- `tests/test_bench_<module>.py` tests `bench/<module>.py`.
- `tests/fakes.py`: in-memory fakes for the Protocol ports, which record their calls.
- `tests/helpers.py`: fixture loaders and builders, such as `load_fixture(pattern, name)`.
- `tests/fixtures/<pattern>/*.html`: minimal, hand-reduced HTML per failure pattern. Never full third-party pages.
- `tests/conftest.py` holds only the tier hook and shared fixtures.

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
- Everything that can run offline must: HTTP behaviour (statuses, redirects, challenge pages, slow responses) is tested against a local `ThreadingHTTPServer`, independent of the HTTP client.

## Headless browser tests

Tests that drive the local Chrome are `integration` tests and skip themselves, with a reason, when Chrome is missing. If together they take more than about 10 s, they move to their own opt-in `browser` tier.

## The benchmark is not tests

`bench/` scores extractors against `corpus/`. It is a dev tool with its own command, not part of the suite. Only its scorer, which will also score `webharvest`, has unit tests.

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
