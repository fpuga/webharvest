# Text pages

Type: task (AFK)
Status: resolved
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

## Answer

Resolved on 2026-12-18, AFK, test-first (`/tdd`): the gate, `decode` and `passthrough` as unit tests, the flow through the `harvest` seam with `FakeFetcher` and `tmp_path`, `--help` in the `cli` tier. No decision of [34](34-plain-text-markdown.md) was reopened; points 1 to 3 under "Choices" are where its text needed a reading, and the human may want to check point 1. Commits: `7b71091` (gate), `3125fca` (decode), `d53a7a2` (passthrough, harvest, `--help`, skill, `architecture.md`).

### What the package has now

- **`gate.py`**: `TEXT_MEDIA_TYPES` (`text/plain`, `text/markdown`, `text/x-markdown`) pass, beside `HTML_MEDIA_TYPES` (both now `frozenset`s). A text-typed body with a NUL byte in its first `BINARY_SNIFF_BYTES` (1445) is `skipped`, `unsupported_content_type`, `<type>, binary body, not processed`, unless it starts with a UTF-16 byte order mark. The `%PDF-` rule runs first (a PDF typed `text/plain` still says `PDF, not processed`). The media-type rules moved into `_unsupported(response)` to keep `gate` under ruff's complexity limit; its interface is unchanged.
- **`decode.py`**: for a text type, no `<meta>` prescan; the rest is the shared rule (BOM, header charset, UTF-8, U+FFFD). `fetch.parse_media_type(content_type)` is the one parser of a media type, used by `Response.media_type` and `decode`.
- **`passthrough.py`** (new, pure): `passthrough(text, media_type) -> Extraction`. A leading U+FEFF removed, `\r\n`/`\r` → `\n`, trailing newlines → exactly one; the document's own frontmatter (first line `---`, closed by a `---` or `...` line; trailing spaces allowed on both) fenced as ` ```yaml `, its delimiter lines included; `Metadata(title=…)`, every other field `None` (no dates read, so `dates.read_date` is not needed); `extractor` `passthrough(<media type>)`; `no_content` with `the text is empty` or `the text holds only its own frontmatter`, and empty Markdown.
- **`harvest._extract`**: decode, then a text type → `passthrough`; anything else → `parse` → `DEFAULT_EXTRACTOR`. The `no_content` and write path after it is shared. A text page builds no `Dom` and saves no image (its `<slug>.images/` is never created).
- **`output.PageFiles.write`** writes the Markdown as given; it used to `strip()` it, which would have eaten a text page's first-line indentation. `harvest` now strips an HTML page's Markdown and adds the final newline, so HTML files are unchanged (the existing `harvest` tests check their bytes).
- **`--help`** (both epilogs): a paragraph under `<slug>.md` (the three types, kept as served, LF and one newline, the fenced frontmatter and the title, `passthrough(<type>)`, links relative to `final_url`, images as written, `--download-images` does not apply to text pages), and the `unsupported_content_type` row names the binary-body detail. No `BREAKING CHANGE:` footer.
- **`skills/webharvest/SKILL.md`**: a section "Documentation sites: try the site's own Markdown first" (`page <site>/llms.txt`, read it, `page URL…` for the pages wanted, webharvest does not follow its links; a page's `.md` twin, `http_error` → harvest the HTML page; text pages kept as served, pointing to `--help`). The placeholder frontmatter and paragraph stay for [38](38-skill-for-page.md).
- **`docs/contributors/architecture.md`**: the branch by media type in "Per page", the gate's and `decode`'s text rules, `write`'s contract, `passthrough.py` in the module map, and the `gate.py`/`fetch.py` rows.
- **Tests** (collected cases): `tests/test_passthrough.py` (unit, 46), 10 new in `test_gate.py`, 8 in `test_decode.py`, 7 in `test_harvest.py` (`TestTextPages`), 2 in `test_cli.py`; `test_output.py`'s "ends with one newline" became "written as given".

### Choices the ticket left open

1. **A byte order mark wins over the header's charset.** 34 decision 2 lists "the header's charset, else a BOM", but also "the same shared decoding stage as HTML", and that stage follows the WHATWG Encoding standard since the human chose `webencodings` in [24](24-page-end-to-end.md)'s second review: the BOM wins and is removed. The two orders differ only when a BOM contradicts the header; header-first would then decode a UTF-16 file as U+FFFD and NULs. Implemented as the shared stage; reopen 34 if the human wants header-first for text.
2. **UTF-16 is not binary.** Decision 3 (a NUL byte → binary) and decision 2 (UTF-16 by BOM) contradict each other literally: UTF-16 text of ASCII characters is half NULs. The WHATWG MIME Sniffing standard's "rules for distinguishing if a resource is text or binary" (§7.2) check the UTF-16 and UTF-8 BOMs before any binary byte, and its resource header (§5.2) is 1445 bytes; the gate follows both. Only NUL is looked for, as decision 3 says, not the standard's wider set of binary data bytes (§3: 0x00–0x08, 0x0B, 0x0E–0x1A, 0x1C–0x1F). Verified by reading the standard (Living Standard of 2 December 2026) on 2026-12-18. Limit: UTF-16 **without** a BOM, declared only by `charset=utf-16`, is skipped as binary.
3. **The title's "first line"** is the first non-blank line of the document, after its own frontmatter when it has one: a `.md` twin with a frontmatter but no `title` key has a blank line before its `# H1`. Only a level-1 ATX heading (up to three spaces of indentation, a closing `#` sequence left out); `##`, `#NoSpace`, a four-space indent and setext headings give no title.
4. **The frontmatter's `title` is read by hand**, on its own line, as a plain scalar (a ` #` comment cut), single-quoted (`''` → `'`) or double-quoted (JSON's escapes; another escape keeps the quoted text as is). A nested `title`, a block scalar (`|`, `>`) or a flow collection gives none, and the heading rule applies. pyyaml stays a bench-only dependency (24, choice 11).
5. **The fence is longer than any backtick run inside the block**, so a frontmatter holding ```` ``` ```` does not close it early (CommonMark's fence rule).
6. **"Exactly one newline"** removes trailing newlines only; spaces on the last line are kept ("nothing else is rewritten").
7. **No `--render always` test**: `renderer` is typed `None` until [29](29-render-escalation.md), and there is no flag. The branch returns before `parse`, so no render can happen on this path; the test goes to 29 (comment there).
8. **`crawl` does not exist yet**: the leaf rule is a comment in [31](31-crawl-discovery.md).

### Verification

- `./scripts/format.sh --quiet`, `./scripts/lint.sh` clean (it failed on `gate`'s complexity, C901/PLR0912, until `_unsupported` was split out).
- `./scripts/test.sh`: 873 passed, coverage of `src/webharvest` 100 % (1464 statements; the gate is 96 %).
- `uv run python -m bench verify`: "results.json is up to date". No output moved: every corpus snapshot goes the HTML path, and the `<meta>` prescan only changed for text types.
- **Live probes** (one `webharvest page` run, 2026-12-18, exit 0, 4 harvested):

  | URL | `Content-Type` | Result |
  | --- | --- | --- |
  | `raw.githubusercontent.com/astral-sh/uv/main/README.md` | `text/plain; charset=utf-8` | `passthrough(text/plain)`, title `uv`, 9853 characters |
  | `docs.astral.sh/uv/llms.txt` | `text/plain; charset=utf-8` | `passthrough(text/plain)`, title `uv`, 5144 characters |
  | `docs.claude.com/en/docs/intro.md` → `platform.claude.com/docs/en/home.md` | `text/markdown` | `passthrough(text/markdown)`, title `Start building with Claude` from its own frontmatter, which is fenced as ` ```yaml ` at the top; MDX `<HomePage>` kept |
  | `www.postgresql.org/robots.txt` | `text/plain; charset=UTF-8` | harvested, no title: the noise case of 34 decision 1, filtered by the agent's request |

  The bodies of the first, second and fourth, compared with a `curl` of the same URL (CRLF → LF, one final newline), are **identical**; none of them served a CR.

### For later tickets

- **29 (render):** render and escalation go in the HTML branch of `harvest._extract`; add the test that `--render always` does not render a text page (comment in 29).
- **31 (crawl):** a discovered text page in scope is harvested and is a leaf (comment in 31).
- **36 (Markdown alternates):** `passthrough` is the path a negotiated or `<link rel="alternate">` Markdown page would take.
- **38 (skill):** what the skill says and what is left (comment in 38).

### Changes the ticket did not ask for

- `fetch.parse_media_type`, shared by `Response.media_type` and `decode`.
- `HTML_MEDIA_TYPES` became a `frozenset`; `gate`'s media-type rules moved into `_unsupported`.
- `PageFiles.write` writes the Markdown as given; the HTML path's `strip()` moved into `harvest._extract`.
- `architecture.md` also gained the gate's and `decode`'s text rules and `write`'s contract, beyond the module map and the flow.
- The `gate` test of unsupported types now uses `text/x-rst` and `text/csv` instead of `text/plain`.
- A comment in ticket 29 (the `--render always` test).


## Comments

**2026-12-18, code review.** The review fixes are in `d59e5fc`. Points 1 and 2 under "Choices" became amendments to [34](34-plain-text-markdown.md)'s decisions 2 and 3; see the comment there. The gate now also treats a body with a UTF-8 BOM, or with a declared UTF-16 charset, as text, which removes the limit named in point 2.

**2026-12-18, code review (continued).** Point 3 under "Choices" is replaced by [34](34-plain-text-markdown.md)'s amended decision 5: blank lines and blockquote lines before the `# H1` are skipped. See the comment there.
