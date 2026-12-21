# Text pages in the corpus

Type: task (AFK)
Status: open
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
