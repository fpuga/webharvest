# Text pages in the corpus

Type: task (AFK)
Status: resolved
Blocked by: 33
Label: wayfinder:task

> Opened on 2026-12-18 from the code review of [Text pages](35-text-pages.md). A live sample of 80 text responses showed real formats that the unit tests only imitate: agent notices before the title, the documents' own frontmatter, BOMs and CRLF. When a platform changes its format, only a corpus case catches it. Not done in 35's review: the bench cannot score a text page yet (below).

## Question

Add text-page cases to the corpus, so that the bench scores webharvest's text path (`passthrough`) on real responses.

Read first: `.scratch/harvester-v2/map.md`; the Answer and Comments of [34](34-plain-text-markdown.md) (decisions 2, 3 and 5 as amended on 2026-12-18); the Answer and Comments of [35](35-text-pages.md); [33](33-webharvest-bench-subject.md); `corpus/README.md`; `bench/README.md`.

Why it waits for 33: `ExtractorSubject` hands the snapshot to the HTML pipeline, so a text case would be scored as HTML and skew every extractor row. Only `WebharvestSubject` runs `harvest`, which sends a text page to `passthrough`. `expect.metadata` has no `title` key either.

Candidates (fetched on 2026-12-18 with webharvest's `HttpxFetcher`; recheck at capture):

| URL | What it exercises |
| --- | --- |
| `https://code.claude.com/docs/en/overview.md` | Mintlify's `.md` twin (`text/markdown`): a frontmatter with `agent:` and no `title`, fenced; a `> ## Documentation Index` notice, then `# Overview` gives the title |
| `https://supabase.com/docs/guides/getting-started.md` | `> Note for AI agents: …` before `# Getting Started` |
| `https://platform.claude.com/docs/en/home.md` | its own frontmatter with `title`; MDX `<HomePage>` kept, with an H1 indented inside it |
| `https://docs.astral.sh/uv/llms.txt` | an `llms.txt` served as `text/plain`, title from its first line |
| `https://www.rfc-editor.org/rfc/rfc9110.txt` | a UTF-8 BOM with `charset=utf-8`: BOM removed; leading blank lines, no title |
| `https://www.gutenberg.org/files/2600/2600-0.txt` | BOM and CRLF: LF only |
| `https://raw.githubusercontent.com/github/docs/main/content/get-started/index.md` | a document that is only frontmatter: `no_content` (34, decision 5) |

Scope:

- Bench: an `ExtractorSubject` gives `n/a` for a text case, decided by the snapshot's captured `Content-Type` and `webharvest.media_type.is_text_page`, not by a new manifest key, unless 33 settles that differently. `WebharvestSubject` scores it.
- Corpus format: a `title` key under `expect.metadata` (plain matching, equality), documented in `corpus/README.md`'s table. Use the existing `regex`/`not_regex` keys for the fenced frontmatter and for "no `\r`", and `diagnostic: no_content` for the frontmatter-only document.
- `corpus/README.md`: a new `kind` or patterns for text pages (`text-page`, `own-frontmatter`, `agent-notice`, `byte-order-mark`, `crlf`), and the inventory updated.
- Every expected string is copied from the captured snapshot, as the manifest's header requires.
- Regenerate `bench/RESULTS.md`; `bench verify`.
- Out of scope: the HTML pages that advertise `<link rel="alternate" type="text/markdown">` (code.claude.com's `…/overview`). Those cases belong to [36](36-markdown-alternates.md)'s slice.

## Comments

**2026-12-21, from [webharvest as a bench subject](33-webharvest-bench-subject.md).** What `WebharvestSubject` (C33 `webharvest@replay`, `bench/extractors/harvest.py`) offers this ticket:

- It runs `harvest()` on the case's URL, so a captured `text/plain` or `text/markdown` response goes through the gate and `passthrough` as the CLI sends it. `SnapshotFetcher` serves the snapshot's `page.html` with the captured `content-type`, whatever the file's name. A BOM and CRLF reach `decode` untouched: `capture.py` writes `resp.content`, the body bytes as received, whatever the type (read on 2026-12-21).
- It scores the `.md` body after the frontmatter, and the frontmatter's `author`, `date_published` and `date_modified` (`read_output`). A `title` key under `expect.metadata` needs `METADATA_FIELDS` (`bench/model.py`) to gain `title`, and `read_output` then reads it from the frontmatter as it reads the others. `ExtractorSubject(…, metadata=True)` (C30) would report it too.
- `diagnostic: no_content` works as it is: a failed record has no file, so its body is empty and the diagnostic is scored.
- Not done here: `n/a` for the `ExtractorSubject` configs on a text case. `load_page` still decodes any snapshot as HTML, so that rule (by the captured `Content-Type` and `media_type.is_text_page`) is still this ticket's. `Snapshot.content_type` already carries the header.

## Answer

Resolved on 2026-12-21 (AFK). The bench now scores webharvest's text path (`passthrough`) on seven real text responses through C33 `webharvest@replay`. Every other config records those cases as `skipped` with each assertion `n/a`. No outcome of the 39 earlier cases moved. Commits: `a29365d` (bench: `title`, `n/a` on text pages) and `3e79be6` (corpus: the seven cases, results regenerated). Nothing in `src/webharvest` changed.

### Candidates rechecked, then captured

One GET per URL with webharvest's `HttpxFetcher` (scratch probe, 2026-12-21), then `uv run corpus/capture.py <ids>` the same day. All seven still serve what the table above says, so none was discarded:

| Case id | `Content-Type` (captured) | Checked |
| --- | --- | --- |
| `text-claude-code-overview-md` | `text/markdown; charset=utf-8` | frontmatter with `agent:` and no `title`, `> ## Documentation Index`, then `# Overview` |
| `text-supabase-getting-started-md` | `text/markdown; charset=utf-8` | `> Note for AI agents: …`, then `# Getting Started` |
| `text-claude-platform-home-md` | `text/markdown; charset=utf-8` | frontmatter with `title: Start building with Claude`, `<HomePage>` with `  # Start building with Claude` inside |
| `text-uv-llms-txt` | `text/plain; charset=utf-8` | first line `# uv` |
| `text-rfc9110-txt` | `text/plain;charset=utf-8` | UTF-8 BOM, then four blank lines; no CR |
| `text-gutenberg-war-and-peace-txt` | `text/plain; charset=utf-8` | UTF-8 BOM, 66 032 CRs (CRLF), 3.4 MB |
| `text-github-docs-frontmatter-only-md` | `text/plain; charset=utf-8` | 2407 bytes, all frontmatter (`---` … `---`) |

Every `meta.json` records `robots_allowed: true` and status 200, and none of the captures redirected.

### What was built

- **`bench/model.py`**: `METADATA_FIELDS` is now `("title", "author", "date_published", "date_modified")`. `read_output` (C33) and `ExtractorSubject(…, metadata=True)` (C30) build their `metadata` from it, so both report `title` with no code of their own. `Status.SKIPPED` documents the text-page case.
- **`bench/scoring.py`**: `title` is compared for equality after plain matching, and `""` expects no title, so the RFC and Gutenberg cases assert that no title is reported. A failure says `reported another value` and does not quote the page, as for `author`. The new `not_applicable(expect, page_url)` scores every expected item as `n/a`.
- **`bench/corpus.py`**: `check_html(case)` raises `TextPageError` (a `SkippedError`) when `media_type.is_text_page(parse_media_type(<captured content-type>))`. **`bench/runner.py`**: `run_one` calls it for every subject that is not a `HarvestSubject`. The outcome is `skipped`, with a reason (`text page (text/markdown): only webharvest@replay harvests it`) and every assertion `n/a`. No new manifest key: 33 settled nothing different.
- **`corpus/manifest.yaml`**: the seven cases under a new "text pages" section. Every string is copied from the snapshot. The fenced frontmatter, the H1, `<HomePage>`, the BOM's removal with the blank lines kept, LF only and the one final newline are `regex`/`not_regex`. Content and links are `contains`/`links`. The frontmatter-only document is `diagnostic: no_content`.
- **`corpus/README.md`**: `kind: text-page` and what it means; `status: control` widened to text pages; the `title` rule in the `metadata` row; the `n/a` rule for plain extractors; a "Text pages" row in the pattern vocabulary (`own-frontmatter`, `frontmatter-only`, `agent-notice`, `byte-order-mark`, `crlf`); and the inventory (46 cases; 9 `control`). **`bench/README.md`**: a "Text pages" paragraph and `title` among what C33 reads.
- **Tests**: scorer (`title` equal → pass, containing only → fail, `""` → pass/fail; `not_applicable`); runner (a `text/markdown` snapshot is skipped with `n/a` and never reaches the subject, a `text/html` one is extracted); `WebharvestSubject` on a text page with a BOM, CRLF and an agent notice (body LF, `title` from the H1). Two existing tests now expect the `title` key/column.

### Choices the ticket left open

1. **`skipped` + `n/a`, not `ok` + `n/a`.** The ticket says `n/a`. Each assertion is recorded `n/a`, and the record is `skipped`, because the subject never ran. With `ok`, the record would add a 0 s runtime to `timings.json` and an empty `.md` to the output cache. The report treats both the same (neither is scored); the matrix shows `skip`, and "Scorer validation" shows the reason for `harvest_web`.
2. **`check_html` before `load_page`, not inside it.** `corpus_fingerprint` reads `page.html` through `load_page`, so a text case keeps its `static` hash. `verify` therefore still sees a recaptured text page, which C33 reads.
3. **`status: control`.** None of the four statuses fits a text page exactly: these cases record no trafilatura failure. `control` ("makes regressions visible") is the closest, and its definition now names text pages. The status only feeds the `harvest_web` verdict, which is skipped for these cases.
4. **`kind: text-page` and patterns**: the kind is `text-page`, so the pattern list leaves it out. `frontmatter-only` was added to the ticket's tags, for the GitHub Docs case. uv's `llms.txt` has no pattern.
5. **`incident`**: the date and source of each candidate (34's Answer of 2026-12-16 or its Comments of 2026-12-18; 40's table for the GitHub Docs file), which `capture.py` uses for the Wayback lookup.

### Scores

- C33 `webharvest@replay` on the text cases: 30/30, of which `metadata: title` 6/6 (Overview, Getting Started, Start building with Claude, uv, and none for the RFC and Gutenberg) and `diagnostic: no_content` 1/1. Overall: all 174/181, body 155/162 (from 131/138), 39/44 cases passed (body).
- C1–C32: 161 new `skipped` records (23 configs × 7 cases; the `@rendered` configs do not apply, since there is no `rendered.html`). No earlier record changed, and neither did any config's `command` or the earlier snapshots' fingerprints (diff of `results.json` before and after). `RESULTS.md` gains the `title` column (C33 6/6, every other config `—`) and the five pattern rows.
- **The assertions tell the path apart**: each snapshot's raw bytes, decoded as UTF-8 and scored with no title (scratch probe), fail the assertions that `passthrough` makes pass: the fenced frontmatter (2), the title (4), the BOM and the blank lines (RFC), the BOM, the CRs and the final newline (Gutenberg), and `no_content`.

### Verification

`./scripts/format.sh --quiet` and `./scripts/lint.sh` are clean. `./scripts/test.sh`: 1385 passed, coverage 100 %. `uv run python -m bench run` regenerated `RESULTS.md`, and `uv run python -m bench verify` passes at both commits ("results.json is up to date").

### Changes the ticket did not ask for

- The `frontmatter-only` pattern tag.
- `status: control`'s definition in `corpus/README.md` now covers text pages.
- C30 (`scope-markdownify+meta`) now reports `title` on every page, a consequence of `METADATA_FIELDS`; no HTML case asserts it.
- `corpus/README.md`: the intro mentions text pages, and the `page.html` row says "whatever the status or type".
- `bench/README.md`: a "Text pages" paragraph, and `title` among what C33 reads.
- `Status.SKIPPED`'s docstring; two existing tests updated for the `title` key and column.

### Code review (2026-12-21, `/code-review` from `2a9f1f3` included, two axes)

The fixes were folded into the two commits above, so their hashes changed (`2a9f1f3` → `a29365d`, `eb3d717` → `3e79be6`); the old head is tagged `backup/ticket-40-pre-review`. No outcome moved: `results.json` changed only in the manifest's sha256 and `bench verify` passes.

- Spec: the Gutenberg case's `not_regex: '\r'` could not fail. `read_output` (`bench/extractors/harvest.py`, C33) read the page file with `read_text` in universal-newline mode, which turns every `\r\n` and lone `\r` into `\n` before scoring. It now reads with `newline=""`, and a new test checks that a written `\r` reaches the scorer. The Answer's "the CRs" above came from a probe that skipped `read_output`; it holds now.
- Standards, fixed: `corpus/README.md`'s intro no longer says every expectation comes from "the page's own HTML"; one table, `METADATA_RULES` in `bench/scoring.py`, gives each `metadata` field its match and its failure detail (it was two `if` cascades on the field name), and a test checks it covers `METADATA_FIELDS`; `not_applicable`'s docstring says it scores an empty extraction only to list the items with their targets; the runner catches `TextPageError` in its own `except` instead of testing the exception's class, with one `_skipped` helper; the `TextPageError` and `Status.SKIPPED` docstrings no longer restate `bench/README.md`'s rule; one blank line before the manifest's text-pages section.
- Kept, as the human decided: `check_html` and `load_page` each read the snapshot's `meta.json` (one small read per case and config), since checking inside `load_page` would undo choice 2 above.
- Not a finding: the text-pages header in `manifest.yaml` is as wide as the others (79 columns).

Verification: `./scripts/format.sh --quiet` and `./scripts/lint.sh` clean; `./scripts/test.sh` 1387 passed, coverage 100 %; `uv run python -m bench run`, then `bench verify` ("results.json is up to date").
