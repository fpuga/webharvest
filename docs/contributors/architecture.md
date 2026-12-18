# Architecture

The package as it is today: its seam, what happens to a page, its ports and its modules. Why it has this shape is in [ADR 0001](../adr/0001-package-seams.md), which records the design as decided on 2026-12-16, including the parts not built yet. The rules for writing code inside this shape are in [Python code guidelines](python-code-guidelines.md#architecture--layering).

This document describes only what exists in `src/webharvest/`. `./scripts/lint.sh` checks the [module map](#module-map) against it.

## The seam

```python
harvest(request: HarvestRequest, *, fetcher: Fetcher, renderer: None) -> Manifest
```

- `cli.py` turns flags and environment variables into a `HarvestRequest(urls, out_dir, download_images)`. The request validates itself on construction and raises `InvalidRequestError` before any I/O.
- `cli.py` builds the `HttpxFetcher`, calls `harvest` and prints `summary(manifest, manifest_path(out_dir))`. It returns `exit_code_for(manifest.records)`.
- `harvest` writes the output directory itself, through `OutputDir`. It writes `manifest.json` before the first fetch and again after each page, so an interrupted run keeps what was done. It returns the same `Manifest(records, run)` it wrote last.
- `renderer` is typed `None` until the render slice ([ticket 29](../../.scratch/harvester-v2/issues/29-render-escalation.md)).

## Per page

`Frontier` (the requested URLs, each once) → `fetcher.fetch` → `gate` → `OutputDir.page_files` → `decode` → by media type:

- a text page (`media_type.is_text_page`) → `passthrough` → `PageFiles.write`: no `Dom`, no image and no render;
- anything else the gate let through, which is HTML, typed or not → `parse` → `DEFAULT_EXTRACTOR.extract` → `PageFiles.write`.

The rest of the flow:

- `harvest` builds `OutputDir` with the `fetcher` it received as its `downloader` when the request asks to download images, and with none otherwise. `page_files` takes the slug of the final URL before the extraction, because the page's images are saved while it is extracted and share the slug with its Markdown file. It builds the page's `DirectoryImageSink` with that `downloader`.
- A `FetchError` ends the page as `failed`, with its diagnostic.
- A gate diagnostic ends it as `skipped` (`unsupported_content_type`) or `failed` (any other). The gate lets HTML and text pages through, and skips a text-typed body that is binary.
- `decode` picks its rule by media type: a text page has no `<meta>` prescan.
- `PageFiles.write` writes the Markdown as it is given: `DEFAULT_EXTRACTOR`'s post-processing step `trim_whitespace` removes the whitespace the converter leaves around an HTML page's Markdown, and `passthrough` ends a text page with one newline.
- An extraction with `no_content` ends it as `failed`: `PageFiles.discard` removes the images saved for it and frees its slug. Every other extraction is `harvested` and written.

## The extraction pipeline

`Extractor(prepass, main_content, converter, postprocess, loss)` in `extract.py`. Its `extract(dom, *, images)` reads the page's metadata (`read_metadata`, with its own main content) from the untouched tree, runs the pre-pass steps on it, selects the main content, asks the `ImageSink` it is given about each image of the main content (`localise_images`), converts it, runs the post-processing steps on the Markdown, and last asks the `LossDetector` to compare the converter's input with the final Markdown: `no_content` when the Markdown is empty, `suspected_loss` when it may miss content. Its diagnostics follow the image stage's. `DEFAULT_EXTRACTOR` has the pre-pass `PREPASS_STEPS`, `DEFAULT_MAIN_CONTENT`, `Markdownify`, the post-processing step `trim_whitespace`, and `DEFAULT_LOSS_DETECTOR`. The bench builds its variants from it with `dataclasses.replace`, without the pre-pass, which every `+pp` config adds back, and calibrates the detector's thresholds with them ([bench/README.md](../../bench/README.md#how-it-works)).

## Ports

| Port                       | Interface                                                         | Adapters                                                                              |
| -------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| `Fetcher` (`fetch.py`)     | `fetch(url) -> Response`; raises `FetchError` without a response  | `HttpxFetcher`; `FakeFetcher` (tests)                                                 |
| `ImageSink` (`images.py`)  | `localise(src, index) -> str`, total; raises `ImageDownloadError` | `DirectoryImageSink`; `FakeImageSink` (tests); bench `KeepSources`                    |
| `Converter` (`convert.py`) | `convert(html) -> str` and `label`; raises `ConversionError`      | `Markdownify`; `FakeConverter` (tests); bench `SubprocessConverter` (`HTMD`), `Xberg` |

Which I/O gets a port, and who builds each adapter, is in [Python code guidelines](python-code-guidelines.md#architecture--layering). A change that would need a second kind of output, such as stdout, an archive or an in-memory directory for the bench, is the trigger to make `OutputDir` a port that `cli.py` builds and passes in (decided in [ticket 37](../../.scratch/harvester-v2/issues/37-code-docs-coherence.md)).

## Module map

| Module            | What it holds                                                                                                  |
| ----------------- | -------------------------------------------------------------------------------------------------------------- |
| `cli.py`          | The composition root: arguments, `--help`, adapters, printing, exit codes.                                     |
| `config.py`       | `Settings` and the precedence flag > environment variable > default.                                           |
| `exit_code.py`    | `ExitCode` and `exit_code_for(records)`.                                                                       |
| `harvest.py`      | The seam: `HarvestRequest`, `harvest`, the per-page flow and outcomes.                                         |
| `crawl.py`        | `Frontier` and `QueuedUrl`: the URLs a harvest visits, in order, each once.                                    |
| `fetch.py`        | The `Fetcher` port, `Response`, `FetchError`, `HttpxFetcher` and `url_problem`.                                |
| `media_type.py`   | `parse_media_type`, `is_text_page`, `HTML_MEDIA_TYPES` and `TEXT_MEDIA_TYPES`: which kind of page a type is.   |
| `gate.py`         | `gate(response)`: whether a response holds a page to harvest.                                                  |
| `decode.py`       | `decode(body, content_type)` and `declared_encoding`: bytes to text, as a browser would decode them.           |
| `dom.py`          | `Dom`, `parse`, `parse_fragment`, `serialise` and the visible text; the only module that creates lxml parsers. |
| `url.py`          | `resolve(base, url)`: a URL resolved as RFC 3986 and browsers do.                                              |
| `passthrough.py`  | `passthrough(text, media_type)`: a text page kept as served, its own frontmatter fenced, its title.            |
| `extract.py`      | `Extractor`, `Extraction`, `trim_whitespace` and `DEFAULT_EXTRACTOR`.                                          |
| `prepass.py`      | `DomStep` and `PREPASS_STEPS`: text-less markers as text, hidden content shown, URLs absolute.                 |
| `main_content.py` | `MainContent` and `Selection`: the part of the page that is converted.                                         |
| `images.py`       | The `ImageSink` port, `ImageDownloadError`, `image_source` and `localise_images`: the body-image stage.        |
| `image_files.py`  | `decode_data_uri`, `check_image` and `image_file_name`: what a body image is saved as.                         |
| `convert.py`      | The `Converter` port, `Markdownify` and `code_language`.                                                       |
| `loss.py`         | `LossDetector` and `DEFAULT_LOSS_DETECTOR`: whether the Markdown may miss content of the main content.         |
| `metadata.py`     | `Metadata` and `read_metadata`: what the page declares about itself.                                           |
| `dates.py`        | `read_date`, `iso_8601` and `timestamp`: dates as a page declares them and webharvest writes them.             |
| `diagnostics.py`  | `Code`, the closed list of diagnostic codes, and `Diagnostic`.                                                 |
| `manifest.py`     | `Manifest`, `PageRecord`, `Outcome`, `Origin`, `RunInfo` and their JSON.                                       |
| `frontmatter.py`  | `Frontmatter`: the YAML block at the top of a page's Markdown file.                                            |
| `output.py`       | `OutputDir`, `PageFiles`, `DirectoryImageSink`, `slug` and `manifest_path`: the files a harvest writes.        |
| `summary.py`      | `summary(manifest, manifest_path)`: the stdout summary.                                                        |
