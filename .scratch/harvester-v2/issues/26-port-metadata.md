# Metadata reader and ISO 8601 dates

Type: task (AFK)
Status: open
Blocked by: 22, 24
Label: wayfinder:task

## Question

Port the metadata reader into `src/webharvest/metadata.py` and fill the frontmatter fields.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Choose the extraction strategy](06-extraction-strategy.md) §6; the 2026-12-13 comment of [Output contract](04-output-contract.md) (ISO 8601 rules).

Scope:

- `Metadata` and `read_metadata(dom)`, ported from `bench/metadata.py` with its tests; `extract` calls it on the tree before the pre-pass.
- Dates normalised to ISO 8601 (date-time with offset when the source has one, else `YYYY-MM-DD`); a value that does not parse does not count; human-readable dates only in unambiguous forms; stdlib only.
- `title` and `language` (`headline`/`og:title`/`<title>`, `<html lang>`).
- Frontmatter gains `author`, `date_published`, `date_modified`, `title`, `language`; `--help` documents the date format.
- Bench: C30 built from `ExtractorSubject`; delete `bench/metadata.py`; `bench verify`.

## Comments

**2026-12-17, from [ticket 25](25-port-prepass.md).** The derived `+meta` rows read the pre-passed HTML, serialised again, so their body may differ from their body subject's `+pp` config (the two Altova pages, one empty list bullet). Building C30 from `ExtractorSubject` ends that for C30. C25 (`scope-htmd+meta`, trafilatura's and htmldate's metadata) stays derived and keeps the difference: decide here whether its pre-pass should apply to the body only.
