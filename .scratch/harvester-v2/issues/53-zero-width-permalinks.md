# Links from a heading to itself survive

Type: task (AFK)
Status: open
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
