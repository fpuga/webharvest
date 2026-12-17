# Metadata reader and ISO 8601 dates

Type: task (AFK)
Status: resolved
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

## Answer

Done on 2026-12-17, test-first (`/tdd`) at the seams the human confirmed: `read_metadata` and `iso_date` (unit), `Extractor.extract` (unit), `harvest`'s frontmatter (integration), `--help` (cli), the bench's `ExtractorSubject` and `with_prepass` (unit). One commit: `feat(metadata)` (`08a2275`). Facts below were checked by running the code; the commands are given.

### What was built

- **`src/webharvest/metadata.py`** (`git mv` of `bench/metadata.py`): `Metadata(title, author, date_published, date_modified, language)`, every field `None` when the page does not declare it (`Metadata()` is a page that declares nothing), and `read_metadata(dom)`. The sources and their order are 06 §6's, unchanged, plus `title` (article `headline` → `og:title` → the head's `<title>`) and `language` (`<html lang>`). A value that is empty, or not a date for a date field, does not count, and the next one is tried, within a source as well as across sources (the second `<meta>` when the first is not a date).
- **`iso_date(text)`**, public: `datetime.fromisoformat` first (Python 3.14 reads basic and extended ISO 8601, week dates, `Z`, `+0000` and a space before the offset); a date-time with an offset keeps it, to the second, with `Z` for a zero offset; anything else, a naive date-time included, gives `YYYY-MM-DD`. Otherwise five `strptime` formats with the month as an English word and a 4-digit year (`10 December 2025`, `10 Dec 2025`, `December 10, 2025`, `Dec 10, 2025`, `December 10 2025`, any case). `03/04/2025`, `04.03.2025`, a 2-digit year, a bare year, `2026-13-01` and Hugo's `2015-08-18 11:14:21 +0000 +0000` are not dates. Probed on Python 3.14.2 before writing the tests (`datetime.fromisoformat` over 15 forms).
- **`Extractor.extract`** calls `read_metadata(dom)` before the pre-pass into the new `Extraction.metadata`. A `ConversionError` extraction has `Metadata()`: its page fails and nothing is written.
- **Frontmatter**: `Frontmatter` takes the page's `Metadata` instead of five fields of its own, as it took the `PageRecord` in 24; the file is unchanged in shape (contract order, `None` omitted).
- **`--help`**: the frontmatter list now reads `… fetched_at (UTC, ISO 8601), title, author, date_published, date_modified (ISO 8601: a date-time with its offset when the page gives one, else YYYY-MM-DD), language, extractor …`. Nothing about where each field is read from (the human's choice: the sources stay free to change).
- **Tests**: `tests/test_bench_metadata.py` → `tests/test_metadata.py` (`git mv`), the 14 tests adapted to `parse(html, url)` and `None`; new classes `TestIsoDate`, `TestDates` (normalised output, an invalid value gives way, an invalid `<time>` skipped, no valid value omits the field), `TestTitle` (each source, whitespace, an `<svg><title>` is not the page's) and `TestLanguage`. Plus two in `test_extract.py` (the metadata is the page's; read before the pre-pass: a step deleting `lang` does not change it), one in `test_harvest.py` (the five fields in place and normalised), two in `test_cli.py` (order and date format, in both `--help`s), four in `test_bench_pipeline.py`.

### Decisions taken with the human (2026-12-17)

1. **C25's pre-pass applies to its body only.** Measured first (script in the session scratchpad, `c25_probe.py`, all 37 static cases): body-only against today's derived row changed no body output, no metadata value and no assertion (body 100/112, metadata 10/13 either way); htmd does not emit the Altova empty bullet. Chosen because C25 and C30 then both read metadata from the untouched page, as webharvest does, and `bench/README.md` loses its caveat. `with_prepass` gives a `BodyPlusMetadata` the pre-pass on its `body`; its `command` now shows the body's stages instead of its name.
2. **Seams** as listed above, `iso_date` public.
3. **Date format**: to the second, `Z` for UTC (as `fetched_at`), the source's offset kept otherwise, a naive date-time as its date.
4. **`--help`**: field names and the date format only.

### Choices the ticket left open

- **C30 is `ExtractorSubject("scope-markdownify+meta", EXTRACTOR_WITHOUT_PREPASS, metadata=True)`** (`PIPELINE_WITH_METADATA` in `bench/configs.py`). Only a subject built with `metadata=True` reports metadata, so the other `scope-*` configs keep their metadata assertions `n/a` and nothing else moves; C30 would otherwise duplicate C26. Its `command` starts with `read_metadata →`, and its family is now `boundary+converter` (it is the pipeline, not a derived row). The id is kept so the row stays comparable.
- **`METADATA_FIELDS`** moved from `bench/report.py` to `bench/model.py`, which both the report and `ExtractorSubject` read.
- **Whitespace** in `title` and in an `og:title` or JSON-LD `headline` is collapsed to one space (a `<title>` often spans lines); author names keep the prototype's rules.
- **The `<title>` is `/html/head/title`**: an SVG icon's `<title>` in the body is not the page's.

### `bench verify`

Baseline `verify` passed before any change (36 s). After it, the diff was exactly: the `command` of C25 and C30, C30's `family` (`derived` → `boundary+converter`), and the `output_sha256`/`output_chars` of C30 on `altova-databasespy-editions` (25,393 → 25,401) and `altova-databasespy-whatsnew` (52,609 → 52,617). Those two now equal `scope-markdownify+pp@static`'s hashes (checked in `results.json`): the in-DOM pipeline's output that ticket 25 described, replacing the re-serialised one. **No assertion, status, reason or detail moved**, C30's metadata included (13/13: the scorer checks the `YYYY-MM-DD` prefix, which normalisation keeps). Re-baselined with `bench run`, `timings.json` restored from git (only runtimes moved), `bench report`; `RESULTS.md` changes only in the C25 and C30 rows of the config table. `verify` then passes: "results.json is up to date".

### Verification

- **Probe on the corpus** (`meta_probe.py`, scratchpad): `read_metadata` on the 37 static snapshots. Against the prototype's raw values, every date is the same day, now normalised (`2021-09-10T11:16:32.000Z` → `2021-09-10T11:16:32Z`, thebuild's `…21:09:30.003190-07:00` → `…21:09:30-07:00`, Redgate's `31 July 2026` → `2026-07-31`, PostgreSQL's naive `2026-11-19T14:06:20.852311` → `2026-11-19`), except enterprisecraftsmanship's `datePublished`: Hugo's `2015-08-18 11:14:21 +0000 +0000` does not parse and no other source has a date, so the field is omitted (no assertion on it). Every page with content has a `title`; all but xsql's iframe page have a `language`.
- `./scripts/format.sh --quiet`, `./scripts/lint.sh --all` (module map included): clean.
- `./scripts/test.sh`: 548 passed, coverage of `src/webharvest` 100 % (962 statements). The gate stays at 96 %: coverage was already 100 %, so there is no gain to ratchet on.
- `uv run python -m bench verify`: "results.json is up to date".

### Left for other tickets

- Comments in [Text pages](35-text-pages.md) (`Extraction.metadata` for a text page) and [webharvest as a bench subject](33-webharvest-bench-subject.md) (C30 against the real frontmatter).

### Changes the ticket did not ask for

- `iso_date` is public, with its own tests (seam agreed with the human).
- `Metadata`'s fields default to `None`.
- `Frontmatter` takes a `Metadata` instead of five fields of its own.
- `ExtractorSubject.metadata`, and C30's family is now `boundary+converter`.
- C25's pre-pass on its body only, and `BodyPlusMetadata.command` shows the body's stages (decided by the human).
- `METADATA_FIELDS` moved to `bench/model.py`.
- `docs/contributors/architecture.md` (module map, the pipeline paragraph), `docs/contributors/testing.md` (no unported prototype left) and `bench/README.md` (the derived row and C30) updated.

## Comments

**2026-12-17, from [ticket 25](25-port-prepass.md).** The derived `+meta` rows read the pre-passed HTML, serialised again, so their body may differ from their body subject's `+pp` config (the two Altova pages, one empty list bullet). Building C30 from `ExtractorSubject` ends that for C30. C25 (`scope-htmd+meta`, trafilatura's and htmldate's metadata) stays derived and keeps the difference: decide here whether its pre-pass should apply to the body only.

**2026-12-17, code review (`/code-review`, two axes).** Fixed after the review, decided with the human:

- `read_metadata(dom, main_content)`: the byline and `<time>` are read in the `Extractor`'s own main content, no longer `DEFAULT_MAIN_CONTENT`'s.
- `src/webharvest/dates.py`: `read_date` (ISO 8601, then a month-as-word form with an optional weekday, ordinal and RFC 2822 time and zone; one regex, English months, never the locale's), `iso_8601` (the one writer: a date as `YYYY-MM-DD`, a date-time to the second with its offset, `Z` for UTC, in UTC when the offset is not whole minutes) and `timestamp` (moved from `manifest.py`). `Metadata`'s dates are `date | datetime`; `Metadata.written()` gives the text the frontmatter and the bench use.
- A date-time without offset is the date written: `24:00` ends its day (Python reads it as 00:00 of the next).
- In a `<meta>`/`itemprop` element, `content` and `datetime` are each tried: a `content` that is not a date gives way to the `datetime`.
- `bench/`: `TakesPrepass` replaces the `isinstance` cascade in `with_prepass`; `bench/README.md` trimmed to concepts and pointers, with the id-stability rule stated once.
- Probe (`date_probe.py`, scratchpad): old and new reader on the 37 static snapshots, written metadata identical. `bench verify`: up to date.
