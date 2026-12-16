# Benchmark

Scores HTML-to-Markdown extractors against the [benchmark corpus](../corpus/README.md), so the extraction strategy is chosen by measurement. Built in [ticket 05](../.scratch/harvester-v2/issues/05-run-benchmark.md); the results are in [`RESULTS.md`](RESULTS.md).

`bench/` is a dev tool outside the wheel, like `corpus/`. Running it is not part of the test suite; which of its modules have tests, and to what bar, is in [Tests for `bench/`](../docs/contributors/testing.md#tests-for-bench).

## Setup

```sh
uv sync                     # Python extractors: the `bench` dependency group
bench/install.sh            # Node extractors (bench/node/), htmd-cli (.cache/bench-tools/), pinned trafilatura (uv cache)
uv run corpus/capture.py    # snapshots, if corpus/snapshots/ is empty (see corpus/README.md)
```

Versions are pinned where each toolchain keeps them: `pyproject.toml`/`uv.lock` for Python, `bench/node/package-lock.json` for Node, `HTMD_CLI_VERSION` in `bench/install.sh` for htmd, and `PINNED` in `bench/configs.py` for the older trafilatura that `harvest_web.py` uses. That one runs in an isolated uv environment, so it does not clash with the newer one in the `bench` group. It runs with `uv run --offline`, so `run` and `verify` never touch the network: `bench/install.sh` puts it in uv's cache, and with a cold cache its configs record an `error` that says to run `bench/install.sh`.

`run` and `verify` check first that every selected config's tool is installed, and exit naming the missing one.

`scripts/clean.sh --all` wipes `.cache/`, and with it htmd and the extracted Markdown; run `bench/install.sh` again afterwards.

## Commands

```sh
uv run python -m bench run                    # every offline config × every case; writes results and RESULTS.md
uv run python -m bench run --case ID --config ID   # a subset; prints failures, writes nothing
uv run python -m bench run --live             # also the Jina Reader ceiling on the live URLs (network); not with --case/--config
uv run python -m bench rescore-ceiling        # re-score the cached ceiling Markdown with the current scorer (no network)
uv run python -m bench report                 # regenerate RESULTS.md from bench/results/*.json
uv run python -m bench verify                 # re-run offline and diff results.json; exit 1 on any change
```

## How it works

- A **config** is a subject, with or without the DOM pre-pass, on one input: `static` (`page.html`) or `rendered` (`rendered.html`). Its id reads `subject[+pp]@input`. A **subject** (`Subject` in `bench/model.py`) is what is measured: a third-party extractor, or webharvest's own pipeline. The configs are listed in `bench/configs.py`, with why each is there. The headless configs run with and without the pre-pass too, so the gain from the rendered DOM and the gain from the pre-pass can be told apart.
- The `rendered` input is the DOM Chrome rendered at capture time (`corpus/capture.py --har`), so the headless path runs offline with no browser at bench time. Only the `har: true` cases have it.
- The **derived** rows (`+meta`) take the body from one config and the metadata from another reader (`bench/extractors/derived.py`): `scope-htmd+meta` from trafilatura's metadata extractor and `htmldate.find_date(original_date=False)`, `scope-markdownify+meta` from `bench/metadata.py`, a prototype of v2's reader (JSON-LD article node, then `<meta>`, then the page inside webharvest's main content; the order is in its docstrings and tests).
- The **`scope-*` configs** measure webharvest's own extraction pipeline (`webharvest.extract`) through `ExtractorSubject` (`bench/extractors/pipeline.py`), which parses the page with `webharvest.dom.parse` and runs an `Extractor` on it. `scope-markdownify` is `DEFAULT_EXTRACTOR`; the others are variants built with `dataclasses.replace(DEFAULT_EXTRACTOR, converter=…)`, whose converters are adapters of webharvest's `Converter` port in the bench: htmd through `SubprocessConverter` (`bench/extractors/rust.py`) and xberg (`Xberg` in `bench/extractors/python_libs.py`). The **main content** (`CONTEXT.md`) they convert, and its rule, are `webharvest.main_content`'s. Their `command` column lists the stages in order: the pre-pass and post-processing steps by name, the main content and the converter by their reprs. The ids keep the word "scope", which predates "main content", so that the rows stay comparable across runs.
- The `Converter` port takes the HTML only, so xberg no longer gets the page URL as `base_url` and keeps relative links relative; making URLs absolute is the job of webharvest's pre-pass. The scorer resolves URLs itself: when xberg lost `base_url` ([ticket 22](../.scratch/harvester-v2/issues/22-pipeline-core.md)), its outputs changed and no assertion moved.
- Each subject gets the snapshot HTML and the capture's final URL, the base for relative links. `page.html` is decoded as a browser would, minus BOM sniffing: the `content-type` charset, else a `<meta charset>` near the start, else UTF-8; an unknown label is skipped, and undecodable bytes are replaced (`bench/corpus.py`). `rendered.html` is UTF-8.
- The **pre-pass** (`bench/prepass.py`) is a rough prototype of the DOM pre-pass that v2 will own; webharvest's `DEFAULT_EXTRACTOR` has no pre-pass yet, so in a `+pp` config the bench runs it on the HTML before the subject. It turns text-less markers into text (SVG labels, empty `role=img` labels, tick/cross icon-font classes outside buttons, marker cell classes like `td.checked`), gives lazy images their `src` over none or a `data:` placeholder, unhides `[hidden]` panels and inline `visibility: hidden` text, unwraps `<details>`, drops permalink anchors, makes `#anchor` links absolute on the page URL and replaces NBSP with spaces. It keeps the page's doctype, and adds none. Every local extractor is scored with and without it. The exact rules are in the module's docstrings and its tests.
- `bench/scoring.py` implements the `expect` keys and matching rules of [`corpus/README.md`](../corpus/README.md), one function per key, with the Markdown syntax in `bench/markdown.py` and the matrix-row parser in `bench/rows.py`. It scores one assertion per expected item: `pass`, `fail` or `n/a`, for an output the subject cannot produce (rule in `corpus/README.md`). A subject's `metadata` dict holds only the fields it can produce. The diagnostic and discovery keys become scorable once `webharvest` itself is a bench subject.
- The **ceiling** (`--live`) sends each case URL, except the discovery cases, to Jina Reader (`r.jina.ai`, keyless, one request every 4 s, under its limit of 20 a minute) and scores the result against the same expectations. Live pages may have drifted from the snapshots. After a scorer change, `rescore-ceiling` scores the cached Markdown in `.cache/bench/output/jina-reader@live/` again, after checking each file against the `output_sha256` it was scored with, and records the date as `rescored_on`. The cache keeps the body only, so the service's metadata becomes `n/a`; `RESULTS.md` compares the ceiling on body assertions anyway. Remote services are a benchmark ceiling only, never part of the CLI; Firecrawl is not used (no account).
- A subject that fails is recorded as `error` and scored as empty output: a subprocess tool that exits non-zero, times out or prints unreadable output, an in-process library that raises its own error type, or a converter that raises webharvest's `ConversionError`. Any other exception is a bench bug and stops the run. A case with nothing to extract (DNS failure, or the conditional `connect_timeout` case when the drop did not recur) is `skipped`.
- **Timeouts.** A subprocess tool gets `TIMEOUT_S` (`bench/extractors/_subprocess.py`), far above the slowest page of a run (see `RESULTS.md`, "Runtime"). A timeout is not retried: it is an `error` whose reason says "timed out", and `verify` reports it as a change to look at, not as noise.

## Files

| Path                            | Committed           | What                                                                          |
| ------------------------------- | ------------------- | ----------------------------------------------------------------------------- |
| `results/results.json`          | yes                 | configs, corpus hashes and per-assertion outcomes: what `verify` checks       |
| `results/timings.json`          | yes                 | wall time per page; not verified                                              |
| `results/ceilings.json`         | yes                 | Jina Reader on the live URLs, with the fetch and re-score dates; not verified |
| `RESULTS.md`                    | yes                 | generated from the JSON files                                                 |
| `.cache/bench/output/<config>/` | **no** (gitignored) | extracted Markdown, one file per case                                         |

Extracted Markdown is third-party content and stays in `.cache/`. The results quote only manifest values and short structural facts (a code-block language, a reported date), never page text.
