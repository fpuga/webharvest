# `webharvest page` end to end

Type: task (AFK)
Status: open
Blocked by: 22, 23
Label: wayfinder:task

## Question

Make `webharvest page URL… --out-dir DIR` work end to end with the minimal pipeline: the tracer bullet every later slice deepens.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) in full (it owns everything `--help` documents); `docs/contributors/cli.md`.

Scope:

- `harvest.py`: `HarvestRequest`, `HarvestReport`, `harvest(request, *, fetcher, renderer)`: one loop over a minimal `Frontier` (`crawl.py`, page mode, discovery off), static fetch → gate → `parse` → `extract` with `DEFAULT_EXTRACTOR` → write. `renderer` is accepted and unused until [29](29-render-escalation.md).
- `manifest.py`: `PageRecord`, `Outcome`, `Origin`, `RunInfo`, JSON. `output.py`: `OutputDir` (slugs, `write_page` with frontmatter that omits missing fields, `write_manifest` atomic after each page). `summary.py`: `summary(report)` (04's order, collapsing, cap, totals line).
- `exit_code.py`: `PARTIAL = 3`, `exit_code_for(records)`; interruption exits 2 with the manifest written.
- `cli.py`: the `page` subcommand, `--out-dir`, `--help` epilog with the diagnostic codes, exit codes and output format. `crawl` is not wired yet.
- Tests through the `harvest` seam with `FakeFetcher` and `tmp_path`; `cli` tier for the CLI.

Flags and environment variables beyond 04's are out of scope.

## Comments

**2026-12-16, input from [Plain-text and Markdown responses](34-plain-text-markdown.md).** No scope added to 24: text pages are [slice 35](35-text-pages.md), blocked by this one. Two things 24 builds will be reused there, so keep them shaped for it: the decoding stage (35 calls it for text without the `<meta>` prescan and with BOM detection), and the `harvest` step after the gate (35 adds a branch by `media_type` before `parse`). The gate stays as 23 left it until 35.
