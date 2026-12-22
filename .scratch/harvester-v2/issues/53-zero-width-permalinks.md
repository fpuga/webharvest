# Links from a heading to itself survive

Type: task (AFK)
Status: resolved
Blocked by: —
Label: wayfinder:task

> Opened on 2026-12-22 by [Migrate database-diff-tools to webharvest](50-migrate-database-diff-tools.md), whose runs found it.

> Widened on 2026-12-22 by the human, after the review of 50: headings whose whole text links to themselves, first left out, are in (part 2).

## Question

Two kinds of link from a heading to itself reach the Markdown. Remove both.

### 1. Permalinks whose text is a zero-width space

`drop_permalinks` (`src/webharvest/prepass.py`) removes the anchors that only link a heading to itself, but keeps those of Docusaurus sites, whose text is a zero-width space.

Evidence (2026-12-22, `0.2.0a1` at `8b3bfaa`):

- `webharvest page 'https://postgres.ai/blog/20210923-zero-downtime-postgres-schema-migrations-lock-timeout-and-retries'` → harvested, no diagnostic, exit 0. Its seven `##` headings end in `[U+200B](…#… "Direct link to …")`. The source is `<a href="#…" class="hash-link" aria-label="Direct link to …">` with U+200B as its text.
- Reduced: a page with two headings, one ending in that anchor and one in `<a href="#b">¶</a>`. The second is dropped, the first kept.
- Cause: `_is_permalink` compares `text_content().strip()` with `PERMALINK_TEXT`, and `str.strip()` does not remove U+200B, which is not whitespace.

The page is already in the corpus (`corpus/manifest.yaml`, the postgres.ai case), without an assertion on its headings.

### 2. Headings whose whole text is the link

PlanetScale gives `### [Describe a database](…#describe-a-database)` and Bytebase `## [State-based version control (declarative)#](…#state-based-version-control-declarative)`. The consumer unlinks them by hand in its snapshots (50).

Evidence (2026-12-22, the corpus' static snapshots): 11 headings, 3 in `planetscale-schemadiff-blog` and 8 in `bytebase-state-vs-migration-blog`; no other page has one. In all 11 the fragment is the heading's own `id`. PlanetScale's source is `<h2 id="x"><a href="#x">Title</a></h2>`; Bytebase's adds a marker of its own inside the link, `<span aria-hidden="true">#</span>`.

Rule: when one link holds the whole text of a heading and points to that heading's own section, drop the link and keep its content, inline markup included (`<code>` in PlanetScale's). A permalink marker in an element of its own inside the link goes too.

Unchanged, each with a test:

- a heading that links to another section or another page;
- a heading where the link holds only part of the text;
- a `#` that belongs to the title's text ("What is new in C#").

## Scope

- Both rules in the pre-pass, test-first: a unit test and a reduced fixture for each, with the negatives above and one for part 1 (a link with visible text next to an invisible character).
- Assertions on the three corpus cases (`postgresai-lock-timeout`, `planetscale-schemadiff-blog`, `bytebase-state-vs-migration-blog`); `bench verify` re-baselined, with every output that moved explained.
- Afterwards, propose to the human the change in `database-diff-tools`: `wiki-ingest`'s `references/article.md` no longer needs to ask for headings to be unlinked by hand. That repository is read only until they approve.

## Answer

Resolved on 2026-12-22. Both rules are in the pre-pass (`src/webharvest/prepass.py`), written test-first.

1. **Zero-width permalinks.** `drop_permalinks` compares the text without zero-width characters (U+200B, U+200C, U+200D, U+2060, U+FEFF). Only U+200B was seen; the others are the same case by another code.
2. **Titles that link to themselves.** New step `unlink_headings`, after `drop_permalinks` (a `¶` beside the link must not count as title text) and before `absolute_urls` (both read `href="#…"`). The link goes when it holds the heading's whole text and its fragment names the heading's own section: the `id` of the heading, an `id`/`name` inside it, or the `id` of an ancestor whose first heading it is, percent-decoded too. The corpus only has the first; the others are my reading of "that heading's own section".

A marker inside the link goes when it is `¶`, `#`, `§` or `🔗` alone in a `<span>` or an `aria-hidden="true"` element. A `#` in the title's text or in `<code>` stays.

Found on the way and fixed: a title that is only the word "link" (`<h3 id="link"><a href="#link">link</a></h3>`) was removed as a permalink.

**Corpus and bench**

- New pattern `heading-self-link` (PlanetScale, Bytebase); `postgresai-lock-timeout` also gets `permalink-anchor-leak`. Eight `regex` assertions on headings; `webharvest@replay` passes them all.
- Outputs that moved: these three pages, in the configs with the pre-pass and in `webharvest@replay`, and no other. In webharvest's, only the 18 headings changed.
- Old assertions that moved: two, `fail` → `pass`, in `readability-lxml-xberg+pp@static` on PlanetScale. xberg dropped a heading that was all link, and now writes it.
- New assertions that fail with the pre-pass: ``## Getting started with `schemadiff` `` in `defuddle+pp` (static and rendered). defuddle writes that title without its code marks, with or without the pre-pass.
- The Jina ceiling was re-scored offline from its cache (`rescore-ceiling`), because the manifest has new assertions. The results also record webharvest's version as `0.2.0a1`: `verify` already failed on that line before this ticket.

**Verified**: default suite (1412 tests, 100 % coverage), `lint.sh`, `bench verify`, and a live harvest of the three pages on 2026-12-22, with no self-link left in a heading.

**Left out**, with no case in the corpus' snapshots (scanned): a link around the heading (`<a href="#x"><h2 id="x">`), and a self-link written with the page's full URL. Both still reach the Markdown as links.

**Consumer**: `wiki-ingest`'s `references/article.md` in `database-diff-tools` no longer asks for headings to be unlinked by hand (`6d776de`, approved by the human).
