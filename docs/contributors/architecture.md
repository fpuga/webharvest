# Architecture

The package as it is today: its seam, what happens to a page, its ports and its modules. Why it has this shape is in [ADR 0001](../adr/0001-package-seams.md), which records the design as decided on 2026-12-16, including the parts not built yet. The rules for writing code inside this shape are in [Python code guidelines](python-code-guidelines.md#architecture--layering).

This document describes only what exists in `src/webharvest/`. `./scripts/lint.sh` checks the [module map](#module-map) against it.

## The seam

```python
harvest(request: HarvestRequest, *, fetcher: Fetcher, renderer: Renderer | None, clock: Clock) -> Manifest
```

- `cli.py` turns flags and environment variables into a `HarvestRequest(urls, out_dir, download_images, render, wayback, crawl)`, where `crawl` is `None` for `page` and a `Crawl(prefix, max_pages)` for `crawl`. The request validates itself on construction and raises `InvalidRequestError` before any I/O.
- `cli.py` builds the `HttpxFetcher`, the `ChromeRenderer` and the `Clock` (`time.sleep` and `time.monotonic`), calls `harvest` and prints `summary(manifest, manifest_path(out_dir))`. It returns `exit_code_for(manifest.records)`.
- `renderer` is `None` when no Chrome is found or with `--render never`; `cli.py` finds Chrome (`chrome.find_chrome`, or `WEBHARVEST_CHROME`, checked only when the mode may render) and exits before any I/O when `--render always` has none. `ChromeRenderer` starts Chrome only at the first render, so a harvest that renders nothing never starts it.
- `harvest` writes the output directory itself, through `OutputDir`. It writes `manifest.json` before the first fetch and again after each page, so an interrupted run keeps what was done. It returns the same `Manifest(records, run)` it wrote last.
- `harvest` wraps the `fetcher` in one `PoliteFetcher` on that `clock` and builds `Robots` over it: every request of the harvest, `robots.txt` and images included, goes through the `PoliteFetcher`, except those to the Wayback Machine.
- With `HarvestRequest.wayback`, `harvest` also builds `Wayback.politely(fetcher, clock)`: a second `PoliteFetcher` over the same `fetcher`, in which every `*.archive.org` host shares one turn (`turn_of`), for the lookups, the captures and the images of a capture.

## Per page

`Frontier` (the requested URLs, each once; in a crawl, what the pages discover too) → `fetch_allowed` (`Robots.allows`, then `PoliteFetcher.fetch`) → `gate` → `decode` → by media type:

- a text page (`media_type.is_text_page`) → `OutputDir.page_files` → `passthrough` → `PageFiles.write`: no `Dom`, no image and no render, whatever `--render` says;
- anything else the gate let through, which is HTML, typed or not → `parse` → the render, when it is due → `OutputDir.page_files` → `DEFAULT_EXTRACTOR.extract` → `PageFiles.write`.

The render of an HTML page, in `harvest`, with the steps of `escalation.py`:

- It is due with `--render always`, or under `auto` when `escalation_signals` fire on the static `Dom`, read before anything changes it (`render_reason`). With `never` it is not.
- The render's navigation waits for the host's turn (`PoliteFetcher.take_turn`), and `render_page` has `renderer.render` load the requested URL. Its result becomes a `Response` (`Rendered.as_response`) that goes through the gate like a static one, then `parse`; the page's record, slug and frontmatter take its final URL and status, and `rendered` comes first among its diagnostics.
- A render that gives no page to extract raises `UnusableRenderError`: without a renderer or when Chrome cannot start (`render_unavailable`), on a `RenderError`, when the gate refuses the rendered response, and under `auto` when the rendered `Dom` has no content (its images discarded).
- Under `auto` the static `Dom` is then extracted, with `UnusableRenderError.static_kept` before the extraction's diagnostics: `render_unavailable`, or `render_error` whose detail starts with the failure's code. With `--render always` the page fails with the failure's diagnostic, its record describing the rendered response when the gate refused it, else no response; a rendered `Dom` without content fails it with `rendered` then `no_content`.

The rest of the flow:

- `harvest` builds `OutputDir` with `download_images` from the request, and names a `downloader` for each page: its `PoliteFetcher`. `page_files` takes the slug of the final URL, the render's after one, before the extraction, because the page's images are saved while it is extracted and share the slug with its Markdown file. It builds the page's `DirectoryImageSink` with that `downloader` when the directory downloads images, and with none otherwise.
- A URL its site's `robots.txt` disallows ends as `skipped`, unfetched. How requests are spaced, retried and checked against `robots.txt` is in the docstrings of `polite.py` and `robots.py`.
- A `FetchError` ends the page as `failed`, with its diagnostic.
- A gate diagnostic ends it as `skipped` (`unsupported_content_type`) or `failed` (any other). The gate lets HTML and text pages through, and skips a text-typed body that is binary.
- `decode` picks its rule by media type: a text page has no `<meta>` prescan.
- `PageFiles.write` writes the Markdown as it is given: `DEFAULT_EXTRACTOR`'s post-processing step `trim_whitespace` removes the whitespace the converter leaves around an HTML page's Markdown, and `passthrough` ends a text page with one newline.
- An extraction with `no_content` ends it as `failed`: `PageFiles.discard` removes the images saved for it and frees its slug. Every other extraction is `harvested` and written.

The Wayback Machine, with `HarvestRequest.wayback`, once the page's record is done:

- It is asked for a page whose record is `failed`, or skipped with `robots_disallowed`: `Wayback.capture` looks up the page's latest capture, fetches its `id_` form and gates it, or raises `WaybackUnavailableError`, whose detail starts with the step and the code that failed.
- A capture is extracted as a static page is, by media type, and never rendered. Its `Dom.base_url` is the capture's URL, so `url.resolve` keeps every URL without a host inside the archive. Its files take the slug of the live record's final URL, or of the requested URL without one, and its `downloader` is the `Wayback`'s fetcher, so that its images take archive.org's turn.
- The record keeps describing the live site (final URL, status, diagnostics), then gets `wayback` and the capture's extraction's diagnostics, and the frontmatter `wayback_url` and `captured_at`. Without a capture, or with one without content, the page fails with `wayback_unavailable` after its own diagnostics.

## The crawl

`page` and `crawl` share `harvest`'s loop over one frontier (`crawl.py`). `page`'s `Frontier` yields the requested URLs as given, and live pages are not read for links (`Frontier.crawling`). With a `Crawl`, `harvest` builds a `CrawlFrontier`, which extends it:

- It yields the seed normalised (`url.normalise`), then each URL a page discovered, breadth first. After each page, `harvest` tells it of the page's record, whether it was fetched (a page `robots.txt` forbids is not, nor a URL the frontier skips) and what it discovered: the record's final URL is never queued again, and the first record, the seed's, sets the `CrawlScope` unless the crawl's prefix did.
- It queues a discovered URL only when it is valid (`fetch.url_problem`), inside the scope and not seen, normalised, and over `https` when the seed is and it is on the scope's host. A page resource by its extension (`mimetypes`) is dropped; a document is queued with the `unsupported_content_type` it is recorded with, unfetched. Once `max_pages` pages were fetched, it yields the rest with `max_pages_reached`. `harvest` records a URL the frontier skips without fetching it.
- `live_page` asks it, after the fetch, whether a discovered URL ended where a harvested page did (`duplicate_of`): the page is then skipped with `duplicate`.
- Discovery (`discover.links`) reads the `Dom` that is extracted, the render's after a render, before the pre-pass changes it: the page's frames and iframes, then its links. A text page is a leaf, and a capture is never read: `archive.py` does not discover.
- Once the seed is visited, the frontier asks the `sitemap_pages` it was built with (`harvest/sitemaps.py`) for the pages the sitemaps of the scope's host list (`/sitemap.xml`, then the `Sitemap:` lines `Robots.sitemaps` gives), and queues them after the seed's discoveries. They are fetched like pages, through `access.fetch_allowed`; a sitemap that cannot be read is an `info` log, never a record.

## The extraction pipeline

`Extractor(prepass, main_content, converter, postprocess, loss)` in `extract.py`. Its `extract(dom, *, images)` reads the page's metadata (`read_metadata`, with its own main content) from the untouched tree, runs the pre-pass steps on it, selects the main content, asks the `ImageSink` it is given about each image of the main content (`localise_images`), converts it, runs the post-processing steps on the Markdown, and last asks the `LossDetector` to compare the converter's input with the final Markdown: `no_content` when the Markdown is empty, `suspected_loss` when it may miss content. Its diagnostics follow the image stage's. `DEFAULT_EXTRACTOR` has the pre-pass `PREPASS_STEPS`, `DEFAULT_MAIN_CONTENT`, `Markdownify`, the post-processing step `trim_whitespace`, and `DEFAULT_LOSS_DETECTOR`. The bench builds its variants from it with `dataclasses.replace`, without the pre-pass, which every `+pp` config adds back, and calibrates the detector's thresholds with them ([bench/README.md](../../bench/README.md#how-it-works)).

## Ports

| Port                       | Interface                                                         | Adapters                                                                                                                                  |
| -------------------------- | ----------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `Fetcher` (`fetch.py`)     | `fetch(url) -> Response`; raises `FetchError` without a response  | `HttpxFetcher`; `PoliteFetcher`, over another `Fetcher`; `FakeFetcher` (tests)                                                            |
| `ImageSink` (`images.py`)  | `localise(src, index) -> str`, total; raises `ImageDownloadError` | `DirectoryImageSink`; `FakeImageSink` (tests); bench `KeepSources`                                                                        |
| `Converter` (`convert.py`) | `convert(html) -> str` and `label`; raises `ConversionError`      | `Markdownify`; `FakeConverter` (tests); bench `SubprocessConverter` (`HTMD`), `Xberg`                                                     |
| `Renderer` (`render.py`)   | `render(url) -> Rendered`; raises `RenderError` without a page    | `ChromeRenderer` (`chrome.py`, Playwright, [ADR 0002](../adr/0002-headless-runtime.md)); `FakeRenderer` (tests); bench `SnapshotRenderer` |

Which I/O gets a port, and who builds each adapter, is in [Python code guidelines](python-code-guidelines.md#architecture--layering). A change that would need a second kind of output, such as stdout, an archive or an in-memory directory for the bench, is the trigger to make `OutputDir` a port that `cli.py` builds and passes in (decided in [ticket 37](../../.scratch/harvester-v2/issues/37-code-docs-coherence.md)).

## Module map

| Module                | What it is for                                                                         |
| --------------------- | -------------------------------------------------------------------------------------- |
| `cli.py`              | The composition root: arguments, `--help`, adapters, printing, exit codes.             |
| `help_topics.py`      | The topics of `webharvest help <topic>`: what is needed to interpret a result.         |
| `config.py`           | Settings and their precedence: flag > environment variable > default.                  |
| `exit_code.py`        | The exit code a run's records call for.                                                |
| `harvest/request.py`  | What a harvest is asked to do, validated before any I/O.                               |
| `harvest/run.py`      | The seam: `harvest` and its loop over the frontier.                                    |
| `harvest/live.py`     | A page from its site: fetched as `robots.txt` allows, gated, rendered when due.        |
| `harvest/archive.py`  | A page from the Wayback Machine, when its site gives none.                             |
| `harvest/content.py`  | What a harvest makes of a response, from the site or the archive, and its record.      |
| `harvest/sitemaps.py` | The pages the sitemaps of a crawl scope's host list.                                   |
| `harvest/access.py`   | A URL fetched only as its `robots.txt` allows, after its `Crawl-delay`.                |
| `crawl.py`            | The URLs a harvest visits, in order, each once, and a crawl's scope.                   |
| `discover.py`         | The URLs a page links to, and those a sitemap lists.                                   |
| `fetch.py`            | The `Fetcher` port and its HTTP adapter: one GET, its response, or why there was none. |
| `polite.py`           | Requests to one host spaced out, and one retry after a short `Retry-After`.            |
| `robots.py`           | Whether a site's `robots.txt` lets webharvest fetch a URL, and its `Crawl-delay`.      |
| `wayback.py`          | The latest capture of a URL in the Wayback Machine, fetched politely.                  |
| `render.py`           | The `Renderer` port, a page's DOM after its JavaScript ran, and `--render`'s modes.    |
| `chrome.py`           | The `Renderer` adapter over the local Chrome; the only module that imports Playwright. |
| `escalation.py`       | Whether an HTML page is rendered, and the page its render gives, gated.                |
| `media_type.py`       | Which kind of page a media type is.                                                    |
| `gate.py`             | Whether a response holds a page to harvest.                                            |
| `decode.py`           | Bytes to text, as a browser would decode them.                                         |
| `dom.py`              | The parsed page and its visible text; the only module that creates lxml parsers.       |
| `url.py`              | URLs resolved as RFC 3986 and browsers do, and inside a capture; a capture's URL.      |
| `passthrough.py`      | A text page kept as served: its own frontmatter fenced, its title.                     |
| `extract.py`          | The [extraction pipeline](#the-extraction-pipeline) and its default.                   |
| `prepass.py`          | The pre-pass steps: text-less markers as text, hidden content shown, URLs absolute.    |
| `main_content.py`     | The part of the page that is converted.                                                |
| `images.py`           | The `ImageSink` port and the body-image stage.                                         |
| `image_files.py`      | What a body image is saved as.                                                         |
| `convert.py`          | The `Converter` port, its default adapter and the language of code blocks.             |
| `loss.py`             | Whether the Markdown may miss content of the main content.                             |
| `metadata.py`         | What the page declares about itself.                                                   |
| `dates.py`            | Dates as a page declares them and webharvest writes them.                              |
| `diagnostics.py`      | Diagnostics and the closed list of their codes.                                        |
| `manifest.py`         | The manifest, its page records and their JSON.                                         |
| `frontmatter.py`      | The YAML block at the top of a page's Markdown file.                                   |
| `output.py`           | The files a harvest writes: its directory, each page's files and images, slugs.        |
| `summary.py`          | The stdout summary.                                                                    |
