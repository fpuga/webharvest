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

- A **config** is a subject, with or without the DOM pre-pass, on one input: `static` (`page.html`) or `rendered` (`rendered.html`), or `replay` for webharvest's whole flow (below). Its id reads `subject[+pp]@input`. A **subject** (`Subject` in `bench/model.py`) is what is measured: a third-party extractor, or webharvest's own pipeline; a `HarvestSubject` is given the case instead of one input. The configs are listed in `bench/configs.py`, with why each is there. The headless configs run with and without the pre-pass too, so the gain from the rendered DOM and the gain from the pre-pass can be told apart. Runs are compared config by config: `RESULTS.md` numbers them `C1`, `C2`… in the order of `offline_configs` (`bench/configs.py`), so a new config goes last and a rebuilt one keeps its id.
- The `rendered` input is the DOM Chrome rendered at capture time (`corpus/capture.py --har`), so the headless path runs offline with no browser at bench time. Only the `har: true` cases have it.
- The **derived** row `scope-htmd+meta` (`BodyPlusMetadata` in `bench/extractors/derived.py`) takes its body from `scope-htmd` and its metadata from trafilatura and htmldate.
- **`scope-markdownify+meta`** is webharvest's pipeline reporting the metadata it reads (`ExtractorSubject(…, metadata=True)`; the sources are `webharvest.metadata`'s). The other `scope-*` configs report none, so their `metadata` assertions are `n/a`.
- The **`scope-*` configs** measure webharvest's own extraction pipeline (`webharvest.extract`) through `ExtractorSubject` (`bench/extractors/pipeline.py`), which parses the page with `webharvest.dom.parse` and runs an `Extractor` on it: `DEFAULT_EXTRACTOR`, or a variant of it with another converter behind webharvest's `Converter` port (`bench/configs.py`). Its image sink is `KeepSources`: every image keeps its absolute `src`, `data:` ones included, and nothing is saved. Their `command` column lists the pipeline's stages in order. The word "scope" in their ids predates "main content" (`CONTEXT.md`).
- **Loss detector.** An `ExtractorSubject` also records what the pipeline reported, the loss detector's `no_content` and `suspected_loss` (`webharvest.loss`), as `pipeline_diagnostics` in its `results.json` records. It is not scored: the `diagnostic*` keys score webharvest's whole flow, gate included, which only `webharvest@replay` runs. The "Loss detector" section of `RESULTS.md` lists it, so the detector's thresholds (`DEFAULT_LOSS_DETECTOR`) are calibrated by reading what `scope-markdownify` reports: nothing on a page without loss. The **`scope-markdownify-any-loss`** configs run the same pipeline with `ANY_LOSS` (`bench/configs.py`), a detector that reports any loss at all, so each loss check's value below perfect is recorded and `verify` sees it move. The other converters' rows show the detector on their real losses.
- The `Converter` port takes the HTML only, so xberg no longer gets the page URL as `base_url` and keeps relative links relative; making URLs absolute is the job of webharvest's pre-pass. The scorer resolves URLs itself: when xberg lost `base_url` ([ticket 22](../.scratch/harvester-v2/issues/22-pipeline-core.md)), its outputs changed and no assertion moved.
- Each subject gets the snapshot HTML and the capture's final URL, the base for relative links. `page.html` is decoded with the captured `content-type` by webharvest's own decoding stage (`webharvest.decode`, whose docstring gives the rule), so the bench reads a page as `webharvest page` does. `rendered.html` is UTF-8.
- The **pre-pass** is webharvest's own, `PREPASS_STEPS` (`webharvest.prepass`; its rules are in that module's docstrings and `tests/test_prepass.py`). A config's subject is built without it, and a `+pp` config adds it (`with_prepass` in `bench/extractors/pipeline.py`): webharvest's pipeline and the derived row place it themselves, so both read the metadata from the original page, as webharvest does; any other subject reads the page's HTML pre-passed and serialised again. Every local extractor is scored with and without it.
- `bench/scoring.py` implements the `expect` keys and matching rules of [`corpus/README.md`](../corpus/README.md), one function per key, with the Markdown syntax in `bench/markdown.py` and the matrix-row parser in `bench/rows.py`. It scores one assertion per expected item: `pass`, `fail` or `n/a`, for an output the subject cannot produce (rule in `corpus/README.md`). A subject's `metadata` dict holds only the fields it can produce. Only `webharvest@replay` produces the diagnostic and discovery keys; for every other config they are `n/a`.
- **`webharvest@replay`** is webharvest's whole flow: `WebharvestSubject` (`bench/extractors/harvest.py`) runs `webharvest.harvest.harvest` on the case's URL with `--render auto`, no image download and no Wayback (the corpus' Wayback cases are explicit `id_` URLs), as `page`, or as `crawl` with the case's `max_pages` for a `discovery` case. It scores what an agent reads: the requested record of `manifest.json` (its diagnostic codes; in a crawl, every record's URLs) and the body and frontmatter metadata of its Markdown file. Its network is the snapshots (`bench/replay.py`): `SnapshotRenderer` serves `rendered.html` and `SnapshotFetcher` answers every fetch, below. Politeness waits on a clock that never sleeps. A `live_only` case and the conditional `connect_timeout` case that did not recur are `skipped`.
- **What `SnapshotFetcher` answers** (decided in [ticket 33](../.scratch/harvester-v2/issues/33-webharvest-bench-subject.md)):
  - a URL that any case captured, as its page or an extra URL, requested or final (normalised by `webharvest.url.normalise`): as captured, with its final URL, status, saved headers and body, or with the `FetchError` of the capture's failure (`error_kind`). Pages that are cases of their own therefore answer a crawl that reaches them;
  - `robots.txt` and sitemaps (a path ending in `.xml`) that nobody captured: 404. No capture keeps a `robots.txt`, and a 404 allows everything (RFC 9309), as every capture that reached its site found (`robots_allowed`, checked on 2026-12-21: 45 of 46 captured URLs; the 46th, pgkit, failed on DNS). A crawl reads only the sitemaps captured as extra URLs;
  - any other URL, a page a crawl discovered that nobody captured: a placeholder text page (`text/plain`, one line naming the URL), harvested, never rendered and with no links. So a `discovery` case measures what its pages' own links and captured sitemaps make the crawl reach (scope, frames, filters, order, `max_pages`) one level past the captured pages, not the pages beyond, nor what a placeholder would redirect to: apgdiff's `/index.php` is harvested offline, while it redirects to `/` live and is a `duplicate`.
  - Rejected: a 404 or a `FetchError` for an uncaptured page (indistinguishable from the real failures, such as pgmig's captured 404, and nothing to count), and capturing every discovered page (hundreds of third-party pages and new network captures; the trigger to revisit is a discovery regression that only pages beyond the captured ones would show).
- **Bench-only diagnostics.** A page whose escalation signals fire and that has no `rendered.html` gets `render_error` (`no rendered.html captured`) and keeps its static content, where the CLI would render it. A probe over every case on 2026-12-21 (ticket 33) found it on the Devart docs seed and its data-sources page, which is also a case of its own, and on xSQL's frame page and navigation frame. No assertion reads it.
- The **ceiling** (`--live`) sends each case URL, except the discovery cases, to Jina Reader (`r.jina.ai`, keyless, one request every 4 s, under its limit of 20 a minute) and scores the result against the same expectations. Live pages may have drifted from the snapshots. After a scorer change, `rescore-ceiling` scores the cached Markdown in `.cache/bench/output/jina-reader@live/` again, after checking each file against the `output_sha256` it was scored with, and records the date as `rescored_on`. The cache keeps the body only, so the service's metadata becomes `n/a`; `RESULTS.md` compares the ceiling on body assertions anyway. Remote services are a benchmark ceiling only, never part of the CLI; Firecrawl is not used (no account).
- A subject that fails is recorded as `error` and scored as empty output: a subprocess tool that exits non-zero, times out or prints unreadable output, an in-process library that raises its own error type, or a converter that raises webharvest's `ConversionError`. Any other exception is a bench bug and stops the run. A case with nothing to extract (DNS failure, or the conditional `connect_timeout` case when the drop did not recur) is `skipped`.
- **Timeouts.** A subprocess tool gets `TIMEOUT_S` (`bench/extractors/_subprocess.py`), far above the slowest page of a run (see `RESULTS.md`, "Runtime"). A timeout is not retried: it is an `error` whose reason says "timed out", and `verify` reports it as a change to look at, not as noise.

## Files

| Path                            | Committed           | What                                                                                                |
| ------------------------------- | ------------------- | --------------------------------------------------------------------------------------------------- |
| `results/results.json`          | yes                 | configs, corpus hashes, per-assertion outcomes and what the pipeline reported: what `verify` checks |
| `results/timings.json`          | yes                 | wall time per page; not verified                                                                    |
| `results/ceilings.json`         | yes                 | Jina Reader on the live URLs, with the fetch and re-score dates; not verified                       |
| `RESULTS.md`                    | yes                 | generated from the JSON files                                                                       |
| `.cache/bench/output/<config>/` | **no** (gitignored) | extracted Markdown, one file per case                                                               |

Extracted Markdown is third-party content and stays in `.cache/`. The results quote only manifest values and short structural facts (a code-block language, a reported date), never page text.
