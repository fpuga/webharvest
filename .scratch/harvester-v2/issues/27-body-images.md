# Body images

Type: task (AFK)
Status: resolved
Blocked by: 24
Label: wayfinder:task

## Question

Add the body-image stage and the image output.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) "Images"; [Choose the extraction strategy](06-extraction-strategy.md) §3 step 5.

Scope:

- `images.py`: `ImageSink` Protocol (`localise(src, index) -> str`), `ImageDownloadError`, and the stage in `extract` (images of the main content in order; `title` = original URL for downloaded `http(s)` images; failures aggregated into one `image_download_failed` with how many and why).
- `output.py`: `DirectoryImageSink` (`<slug>.images/NN-<basename>`, `data:` always decoded with the MIME type's extension, `http(s)` downloaded through the `Fetcher` only with `--download-images`).
- `cli.py`: `--download-images` (and its environment variable if `docs/contributors/cli.md` requires one).
- Bench: `KeepSources`. Tests: `FakeImageSink`; `DirectoryImageSink` with `tmp_path` and `FakeFetcher`.

Very large `data:` images stay in the map's fog.

## Answer

Done on 2026-12-17, AFK, test-first (`/tdd`) at the seams the ticket names: `localise_images` (unit, with `FakeImageSink`), `Extractor.extract` (unit), `DirectoryImageSink` and `PageFiles` (integration, `tmp_path` and `FakeFetcher`), `harvest` (integration), `resolve_settings` (unit) and the CLI (cli, `pytest-httpserver`). Commits: `98c4b8f` (`refactor(output)`: the frontmatter's own module) and `440545e` (`feat(images)`). Nothing in a `## Answer` or in ADR 0001 was reopened.

### Decisions taken with the human (2026-12-17)

1. **`image_evidence` goes to a new ticket**, [39](39-image-evidence.md), blocked by this one. Measured before asking (main content after the pre-pass, 29 static snapshots with images): the corpus' only case (Redgate SDC data types) is an alt-less `<img>` in a `<p>`, not in a table. "Images inside a table" (04's example) fires on 4 pages and misses it; "alt-less content images" catches it and fires on 12 other pages. Ticket 39 has the numbers. Nothing of it is in this slice.
2. **The option is a flag pair**, `--download-images` / `--no-download-images` (`argparse.BooleanOptionalAction`), so that the flag beats `WEBHARVEST_DOWNLOAD_IMAGES` both ways, as `cli.md`'s precedence requires. The variable takes `1, true, yes, on` or `0, false, no, off` in any case; empty is unset (like `WEBHARVEST_LOG_LEVEL`); anything else exits 2 before any request. `--no-download-images` is an addition to the output contract.

### What was built

- **`images.py`**: the `ImageSink` Protocol (`localise(src, index) -> str`, total: any `src` is answered, the image's own when it is not saved), `ImageDownloadError` (its message is the reason), and `localise_images(elements, sink) -> tuple[Diagnostic, ...]`, the stage. It walks every `<img>` of the main content in document order, `index` from 1. A localised `http(s)` image gets its original URL as `title` (over any `title` it had); a `data:` one keeps its attributes but `src`. Failures are one `image_download_failed` that counts images **by `src`** per reason: `1 image not saved: HTTP 404 (Not Found)`, or `3 images not saved: 2 for HTTP 404 (Not Found); 1 for dns_error (…)`. `DATA_SCHEME` and `WEB_SCHEMES` are owned here.
- **`extract.py`**: `extract(dom, *, images: ImageSink)` (the ADR's signature) calls the stage after `MainContent.select` and before the converter; its diagnostics come before `no_content`. Docstring updated.
- **`output.py`**:
  - `OutputDir.page_files(final_url, *, fetcher, download_images) -> PageFiles` takes the page's slug **before** the extraction (24's note: the images folder must share it) and builds the page's `DirectoryImageSink`. `OutputDir.write_page` is gone.
  - `PageFiles(slug, images)`: `write(frontmatter, markdown) -> file name`; `discard()` removes the images it saved and frees the slug, for a page that ends `failed` after its images were saved (a `ConversionError` or empty Markdown). Files an earlier run left in the same folder are kept.
  - `DirectoryImageSink(directory, *, fetcher, download)`: `data:` always decoded (RFC 2397 with the WHATWG's forgiving base64: whitespace ignored, padding optional; no `;base64` means percent-decoded); `http(s)` downloaded through the harvest's `Fetcher` only with `download`; anything else (empty, `ftp:`, `blob:`, relative) returned as it is. Each `src` is saved or fails once: Altova's 176 identical tick images are one request and one file. The folder is created with the first image saved; one that cannot be created is an `OutputDirError` (exit 2, like any unwritable `DIR`).
  - A download fails, as an `ImageDownloadError` and never as an internal error, on: an invalid URL (`url_problem`, before any fetch: `http://[::1/` would otherwise raise `httpx.InvalidURL` inside the fetcher), a `FetchError` (`<code> (<detail>)`), the gate's `challenge` or `http_error` (`HTTP 404 (Not Found)`), and an HTML body (`text/html, not an image`: a login or error page in its place). Any other type is saved as served.
  - Names: `NN-<basename>`, `NN` = `index` zero-padded to two digits. The basename is the URL path's last segment, percent-decoded, every run outside `A-Za-z0-9._-` as `-`, cut to 80 characters with the extension kept; `image` when there is none (a `data:` URI, a path `/`). When the name has no extension, or one longer than 10 characters, the media type's is added, from Python's own `mimetypes` table without the system's (`MimeTypes()`), so names do not depend on the machine's `/etc/mime.types`; an unknown type adds none. The returned `src` is `<slug>.images/NN-<name>`, relative to the `.md`, and needs no escaping (both parts are from safe sets).
- **`frontmatter.py`** (new, `98c4b8f`): `Frontmatter` with `entries()` and `yaml_block()`, moved out of `output.py` as 37's comment suggested before `output.py` grew; its content tests are now `unit` in `tests/test_frontmatter.py`. `slug` stays in `output.py`: it names the files `output.py` writes.
- **`harvest.py`**: `HarvestRequest.download_images` (default `False`); per page, `page_files` after the gate, the sink passed into `_extract`, `discard()` on `no_content`, `PageFiles.write`.
- **`config.py` / `cli.py`**: `Settings.download_images`, `DOWNLOAD_IMAGES_ENV`, `TRUE_VALUES`/`FALSE_VALUES`; the flag pair on `page`. `--help` (both) documents the variable and its values, the `<slug>.images/` folder (`NN-<basename>`, relative links, `data:` always decoded with their type's extension, downloaded images titled with their URL, a failure keeps the URL), and `image_download_failed`. The diagnostics table's outcome column was widened for `harvested`.
- **Bench**: `KeepSources` in `bench/extractors/pipeline.py`; `ExtractorSubject` passes it. `bench/README.md` says so.
- **Tests**: `tests/test_images.py` (unit, 9), `tests/test_output.py` (integration, 39: `TestPageFiles`, `TestDataImages`, `TestWebImages`), `tests/test_frontmatter.py` (unit, 3, moved), 5 in `test_harvest.py` (`TestImages`: a `data:` image without the flag, a web image kept and not fetched without it, downloaded with it, a failed download leaving the page harvested with `image_download_failed` in the manifest and the frontmatter, a failed page leaving no image), 4 in `test_config.py` (`TestDownloadImages`, 13 cases), 5 in `test_cli.py` (`TestDownloadImages`) plus `test_documents_the_images_folder` and two help tests extended, 2 in `test_extract.py`, 2 in `test_bench_pipeline.py`, 3 in `test_fakes.py` for `FakeImageSink`, 1 in `test_harvest_request.py`.

### Choices the ticket left open

- **`PageFiles` instead of a bare `OutputDir.image_sink`.** The ADR names `image_sink`; the slug has to be taken before the extraction and released when the page fails, and the `.md` must use the same one, so one object owns "the files of one page". `OutputDir` still builds the sink (37's rule).
- **`NN` is the image's position among all the main content's images**, saved or not: numbers have gaps when some images stay links, and a file keeps its number with or without the flag.
- **Images are counted by `src`** in the diagnostic, not by occurrence.
- **A `data:` URI that cannot be decoded** is also `image_download_failed` (the closed list has no other code; the detail says `invalid base64 in a data: URI` or `a data: URI without a comma`), and its `src` stays in the Markdown.
- **The extension of the response's type is added only when the name lacks one**: a `.php` serving a PNG keeps `.php`.

### Known limits

- markdownify writes an image as its alt inside a heading, or inside a table cell when the image is not the cell's direct child (`keep_inline_images_in=("td", "th")`). Such an image is still saved, or downloaded with the flag, but the Markdown does not link it: an unreferenced file in `<slug>.images/`. Measured nowhere; noted for ticket 28's `img` count.
- Tracking pixels in the main content (Redgate's `<noscript>` 1×1 GIF is in the body) are downloaded with the flag like any image.
- Downloads have no rate limit until [ticket 30](30-politeness-robots.md) wraps the `Fetcher`.
- Very large `data:` images stay in the map's fog, uncapped.

### `bench verify`

Up to date before the change and after it (`bench verify: results.json is up to date.`): with `KeepSources`, every `src` is unchanged and no `title` is added, so no output moved and nothing was re-baselined.

### Verification

- **TDD**: each behaviour red first, except `KeepSources` and its two tests, written in the same step.
- `./scripts/format.sh --quiet`, `./scripts/lint.sh --all` (module map included): clean.
- `./scripts/test.sh`: 667 passed, coverage of `src/webharvest` 100 % (1,186 statements). The gate stays at 96 %: coverage was already 100 %, so there is no gain to ratchet on.
- **`mimetypes`, probed** (Python 3.14.2): `MimeTypes().guess_extension` gives `.png`, `.jpg`, `.svg`, `.webp`, `.avif`, `.gif`, `.tiff`, `.txt`, and `None` for `image/x-icon`.
- **Corpus probe** (`img_probe.py`, scratchpad): no static snapshot has a `data:` image in its main content, so `bench verify` cannot see the `data:` path; the unit test of `ExtractorSubject` does.
- **Live probe, one page, 4 requests, not in the suite**: `webharvest page https://enterprisecraftsmanship.com/posts/state-vs-migration-driven-database-delivery/ --download-images`: exit 0, the three diagrams saved as `01-2015-08-18-2.png`, `02-2015-08-18-3.png`, `03-2015-08-18-1.png` (`file`: PNG, 815×545, 901×256, 942×221), each written as `![alt](enterprisecraftsmanship.com-posts-….images/NN-….png "https://enterprisecraftsmanship.com/images/2015/….png")`.

### Changes the ticket did not ask for

- `frontmatter.py` split out of `output.py` (`Frontmatter.yaml_block()`), its tests moved to `unit`.
- `OutputDir.write_page` replaced by `OutputDir.page_files` and `PageFiles` (`write`, `discard`).
- `--no-download-images` and the yes/no values of `WEBHARVEST_DOWNLOAD_IMAGES` (decided by the human).
- A failed page's saved images are removed and its slug freed.
- Images deduplicated by `src` (one download, one file).
- The media type's extension added to a downloaded name that has none.
- An HTML response, a challenge and an invalid URL are download failures.
- The `--help` diagnostics table's outcome column widened.
- `docs/contributors/cli.md`: a yes/no option is a `--x`/`--no-x` pair.
- `docs/contributors/testing.md`: a fake's fixture is named by its rule (`fake_<port>`, in `tests/conftest.py`) instead of a list that grows with each port, and `tests/helpers.py` is described without its function names (the human's request). `bench/README.md` (`KeepSources`), `docs/contributors/architecture.md` (flow, ports, module map, `frontmatter.py`).
- Ticket [39](39-image-evidence.md) opened (decided by the human).

### For later tickets

- **28 (loss detector)**: the converter's input already has the localised `src` and `title`, and so does the final Markdown; comment there.
- **33 (bench subject)**: run `harvest` without `download_images`; comment there.
- **38 (skill)**: copy `<slug>.images/` with `<slug>.md`; comment there.
- **39 (`image_evidence`)**: `localise_images` sees every `<img>` of the main content in order: the natural place for the rule.

## Comments

**2026-12-16, from [ticket 37](37-code-docs-coherence.md).** `OutputDir` may build each page's `DirectoryImageSink` (a module may build what it alone determines; `docs/contributors/python-code-guidelines.md`). The sink downloads through the `Fetcher` `harvest` received and never builds its own HTTP client. Update `docs/contributors/architecture.md` (ports table, module map if `images.py` is new) in the same commit. Design question to weigh when adding code to `output.py`: `slug` and the frontmatter's YAML are pure inside an I/O module (their tests are in `tests/test_output_slug.py`, `unit`); if the module keeps growing, consider whether that pure part is a module of its own.

**2026-12-16, from [ticket 25](25-port-prepass.md).** The pre-pass now runs before the body-images stage and resolves every `src` against `dom.base_url` (`absolute_urls`, after `lazy_images`). So `ImageSink.localise` receives an absolute `http(s)` URL, a `data:` URI, or a value left as it was: empty, unparsable, or another scheme. It never receives a relative path.

**2026-12-17, two-axis code review of `98c4b8f` and `440545e` (`/code-review`), and what came of it.**

- **The Answer's "Nothing in a `## Answer` … was reopened" was wrong.** [Ticket 12](12-package-seams.md)'s Answer #11 names `OutputDir.write_page` and `image_sink`; this ticket built `page_files` / `PageFiles`. ADR 0001 itself names neither. The human accepted the deviation; noted in ticket 12's Comments.
- **Accepted by the human as they are, not in 04's wording:** the sanitised and cut basename, with the media type's extension added when it has none; `image_download_failed` for a `data:` URI that cannot be decoded; images counted by `src`; a page that ends `failed` with `no_content` keeping `image_download_failed` in its record although `--help`'s table gives the code with `harvested`. Also: no `BREAKING CHANGE:` footer (the contract only grew) and no `CONTEXT.md` entry for "body image" or "localise".
- **Fixed after the review:**
  - The pure rules of an image's file (`data:` decoding, the check that a download holds an image, `NN-<basename>` and its extension) moved out of `output.py` into `image_files.py`, tested in `unit` (`tests/test_image_files.py`).
  - `images.image_source(src) -> ImageSource` (`DATA`, `WEB`, `OTHER`) replaces the two scheme tests (`startswith(WEB_SCHEMES)` in `images.py`, a slice in `output.py`); `DATA_SCHEME` and `WEB_SCHEMES` are gone from the API.
  - `OutputDir(path, *, downloader: Fetcher | None)`: `harvest` passes its `fetcher` only with `download_images`, once, instead of `fetcher` and `download_images` on every `page_files` call; `DirectoryImageSink` takes the same `downloader`. `OutputDir.release(slug)` owns its slugs; `PageFiles` no longer receives the set.
  - A `data:` image Python's `mimetypes` table has no extension for got none (`image/x-icon` → `01-image`). An explicit table adds `image/x-icon`, `image/jpg`, `image/pjpeg`, `image/x-png`, `image/apng`, `image/x-ms-bmp` and `image/jxl` (probed on Python 3.14.2: `guess_extension` gives `None` for each).
  - A `data:` image that cannot be decoded left its base64 blob in the Markdown. It now keeps only its header up to the comma (`![Chart](data:image/png;base64,)`); one without a comma is kept whole. `--help` says so in the `<slug>.images/` paragraph.
  - `--help`'s two "default: off" are derived from `DEFAULT_DOWNLOAD_IMAGES`; `test_output.py` takes `FakeFetcher` only through `fake_fetcher`.
- **Kept, judged by the review as overridden by a documented rule:** `DirectoryImageSink` turns a `FetchError` into an `ImageDownloadError` (Python code guidelines, "Translate at the adapter boundary"); `localise` returning its own `src` for "not saved" is the port's contract in ADR 0001.
- **Verification:** `./scripts/lint.sh` clean, `./scripts/test.sh` 701 passed with 100 % coverage of `src/webharvest`, `bench verify` up to date.

**2026-12-17, from [ticket 28](28-loss-detector.md).** The first known limit is gone: `Markdownify` writes every image as an image, in a heading or anywhere in a table cell, so a saved image is always linked (approved by the human; 06's comment of the same date).
