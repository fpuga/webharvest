# Body images

Type: task (AFK)
Status: open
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

## Comments

**2026-12-16, from [ticket 37](37-code-docs-coherence.md).** `OutputDir` may build each page's `DirectoryImageSink` (a module may build what it alone determines; `docs/contributors/python-code-guidelines.md`). The sink downloads through the `Fetcher` `harvest` received and never builds its own HTTP client. Update `docs/contributors/architecture.md` (ports table, module map if `images.py` is new) in the same commit. Design question to weigh when adding code to `output.py`: `slug` and the frontmatter's YAML are pure inside an I/O module (their tests are in `tests/test_output_slug.py`, `unit`); if the module keeps growing, consider whether that pure part is a module of its own.
