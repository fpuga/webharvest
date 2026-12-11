# Benchmark

Scores HTML-to-Markdown extractors against the [benchmark corpus](../corpus/README.md), so the extraction strategy is chosen by measurement. Built in [ticket 05](../.scratch/harvester-v2/issues/05-run-benchmark.md); the results are in [`RESULTS.md`](RESULTS.md).

`bench/` is a dev tool outside the wheel, like `corpus/`. Running it is not part of the test suite; which of its modules have tests, and to what bar, is in [Tests for `bench/`](../docs/contributors/testing.md#tests-for-bench).

## Setup

```sh
uv sync                     # Python extractors: the `bench` dependency group
bench/install.sh            # Node extractors (bench/node/) and htmd-cli (.cache/bench-tools/)
uv run corpus/capture.py    # snapshots, if corpus/snapshots/ is empty (see corpus/README.md)
```

Versions are pinned where each toolchain keeps them: `pyproject.toml`/`uv.lock` for Python, `bench/node/package-lock.json` for Node, `HTMD_CLI_VERSION` in `bench/install.sh` for htmd. `trafilatura==2.3.1` (`harvest_web.py`'s version) runs in an isolated uv environment so it does not clash with the newer one in the `bench` group.

`scripts/clean.sh --all` wipes `.cache/`, and with it htmd and the extracted Markdown; run `bench/install.sh` again afterwards.

## Commands

```sh
uv run python -m bench run                    # every offline config × every case; writes results and RESULTS.md
uv run python -m bench run --case ID --config ID   # a subset; prints failures, writes nothing
uv run python -m bench run --live             # also the Jina Reader ceiling on the live URLs (network)
uv run python -m bench report                 # regenerate RESULTS.md from bench/results/*.json
uv run python -m bench verify                 # re-run offline and diff results.json; exit 1 on any change
```

## How it works

- A **config** is an extractor, with or without the DOM pre-pass, on one input: `static` (`page.html`) or `rendered` (`rendered.html`). Its id reads `extractor[+pp]@input`. The configs are listed in `bench/configs.py`, with why each is there.
- The `rendered` input is the DOM Chrome rendered at capture time (`corpus/capture.py --har`), so the headless path runs offline with no browser at bench time. Only the `har: true` cases have it.
- The **derived** row (`+meta`) takes the body from one config and the metadata from trafilatura's metadata extractor and `htmldate.find_date(original_date=False)` (`bench/extractors/derived.py`).
- Each extractor gets the snapshot HTML and the capture's final URL, the base for relative links.
- The **pre-pass** (`bench/prepass.py`) is a rough prototype of the DOM pre-pass that v2 will own. It turns text-less markers into text (SVG and `role=img` labels, tick/cross icon classes, `td.checked`), gives lazy images their `src`, unhides `[hidden]` panels and inline `visibility: hidden` text, unwraps `<details>`, drops permalink anchors, makes `#anchor` links absolute on the page URL and replaces NBSP with spaces. Every local extractor is scored with and without it.
- `bench/scoring.py` implements the `expect` keys and matching rules of [`corpus/README.md`](../corpus/README.md), one function per key, with the Markdown syntax in `bench/markdown.py` and the matrix-row parser in `bench/rows.py`. It scores one assertion per expected item: `pass`, `fail` or `n/a`, for an output the subject cannot produce (rule in `corpus/README.md`). An extractor's `metadata` dict holds only the fields it can produce. The diagnostic and discovery keys become scorable once `webharvest` itself is a bench subject.
- The **ceiling** (`--live`) sends each case URL, except the discovery cases, to Jina Reader (`r.jina.ai`, keyless, one request every 4 s, under its limit of 20 a minute) and scores the result against the same expectations. Live pages may have drifted from the snapshots. Remote services are a benchmark ceiling only, never part of the CLI; Firecrawl is not used (no account).
- A crash or timeout is recorded as `error` and scored as empty output. A case with nothing to extract (DNS failure, or the conditional `connect_timeout` case when the drop did not recur) is `skipped`.

## Files

| Path                            | Committed           | What                                                                    |
| ------------------------------- | ------------------- | ----------------------------------------------------------------------- |
| `results/results.json`          | yes                 | configs, corpus hashes and per-assertion outcomes: what `verify` checks |
| `results/timings.json`          | yes                 | wall time per page; not verified                                        |
| `results/ceilings.json`         | yes                 | Jina Reader on the live URLs, with the fetch date; not verified         |
| `RESULTS.md`                    | yes                 | generated from the JSON files                                           |
| `.cache/bench/output/<config>/` | **no** (gitignored) | extracted Markdown, one file per case                                   |

Extracted Markdown is third-party content and stays in `.cache/`. The results quote only manifest values and short structural facts (a code-block language, a reported date), never page text.
