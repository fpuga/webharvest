# webharvest as a bench subject

Type: task (AFK)
Status: open
Blocked by: 27, 28, 29, 31
Label: wayfinder:task

## Question

Make webharvest itself a bench subject, so the corpus scores its diagnostics, escalation and discovery.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Run the extractor benchmark](05-run-benchmark.md); `corpus/README.md` (`diagnostic*` and `discovery` keys); `bench/README.md`.

Scope:

- `WebharvestSubject`: runs `harvest()` with `SnapshotFetcher` (`page.html` with the captured status and headers) and `SnapshotRenderer`, `--render auto`, a temporary `out_dir`; reads `manifest.json` and the `.md` into the bench's `Extraction` (`diagnostics`, `pages`, `url_diagnostics`).
- Decide how `SnapshotFetcher` serves the URLs of `discovery` cases that have no snapshot of their own.
- Where the loss detector is calibrated, add `diagnostics: [suspected_loss]` assertions to the corpus.
- Regenerate `bench/RESULTS.md`; `bench verify`.
