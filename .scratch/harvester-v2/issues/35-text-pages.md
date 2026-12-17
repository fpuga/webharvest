# Text pages

Type: task (AFK)
Status: open
Blocked by: 24
Label: wayfinder:task

## Question

Harvest `text/plain`, `text/markdown` and `text/x-markdown` responses as text pages (`CONTEXT.md`), kept as served, instead of skipping them as `unsupported_content_type`.

Read first: `.scratch/harvester-v2/map.md`; the Answer of [Plain-text and Markdown responses](34-plain-text-markdown.md) in full (it owns every rule below); [ADR 0001](../../../docs/adr/0001-package-seams.md) ("Per page, in `harvest`", which 34 decision 9 amends); [Output contract](04-output-contract.md) (frontmatter, outcomes); the Answer of [`webharvest page` end to end](24-page-end-to-end.md) (decoding stage, `OutputDir`, frontmatter writer).

Scope:

- `gate.py`: `TEXT_MEDIA_TYPES` let through; a NUL byte in the first bytes of a text-typed body → `unsupported_content_type`, `<media type>, binary body, not processed`; the `%PDF-` rule still first.
- Decoding: the shared stage from 24, for text without the `<meta>` prescan and with BOM detection (UTF-8/UTF-16).
- `passthrough.py`: `passthrough(text, media_type) -> Extraction`, pure: strip BOM, `\n` line endings, exactly one final newline; the document's own leading YAML frontmatter fenced as ` ```yaml `; `title` from that frontmatter, else a first-line ATX `# …`; `extractor` `passthrough(<media type>)`; `no_content` when the body is empty or whitespace.
- `harvest`: after the gate, a text media type goes to `passthrough` and is written; no `Dom`, discovery or render, also with `--render always`.
- `--help`: text and Markdown pages are kept as served, their links are relative to `final_url`, `--download-images` does not apply to them. No `BREAKING CHANGE:` footer (nothing released, 34 decision 8).
- `skills/webharvest/SKILL.md`: on documentation sites, try `page <site>/llms.txt` or the page's `.md` twin first.
- Tests: `gate` and `passthrough` unit tests (each rule, the frontmatter fence and its non-matches, CRLF, BOM, UTF-16, binary); through the `harvest` seam with `FakeFetcher` and `tmp_path` (requested text page harvested; `--render always` does not render it; empty body → `no_content`).
- If `crawl` (31) already exists: a discovered text page in scope is harvested and is a leaf. Otherwise leave a note for 31.

## Comments

**2026-12-16, from [ticket 37](37-code-docs-coherence.md).** ADR 0001 is not amended: `passthrough.py` and the media-type branch after the gate ([ticket 34](34-plain-text-markdown.md), decision 9) go into `docs/contributors/architecture.md` (per-page flow, module map) in this slice's commit. `./scripts/lint.sh` fails until `passthrough.py` is in the module map.

**2026-12-17, from [ticket 26](26-port-metadata.md).** `Extraction` now has a required `metadata: Metadata` field (`webharvest.metadata`), which `harvest` writes to the frontmatter. `passthrough` should return `Metadata(title=…)` with the title it finds, every other field `None`: a text page declares no author, date or language that webharvest reads. Dates, if ever read from a document's own frontmatter, go through `metadata.iso_date`.

**2026-12-17, from the review of [ticket 26](26-port-metadata.md).** `metadata.iso_date` is gone: dates are read by `webharvest.dates.read_date`, which gives a `date` or an aware `datetime`, and `Metadata`'s date fields hold those values (`Metadata.written()` gives them as ISO 8601 text).
