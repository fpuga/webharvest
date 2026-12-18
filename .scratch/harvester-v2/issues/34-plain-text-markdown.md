# Plain-text and Markdown responses

Type: grilling
Status: resolved
Blocked by: 23
Label: wayfinder:grilling

## Question

> Opened on 2026-12-16 by the human, from [Fetch layer and gate](23-fetch-and-gate.md) (Answer, choice 10).

Should `webharvest page`/`crawl` harvest `text/plain` and `text/markdown` responses as they are, instead of skipping them as `unsupported_content_type`?

Read first: `.scratch/harvester-v2/map.md`; the Answer of [23](23-fetch-and-gate.md), choice 10; [Output contract](04-output-contract.md) (frontmatter, `extractor`, diagnostics, outcomes); [ADR 0001](../../../docs/adr/0001-package-seams.md) ("Per page, in `harvest`").

What is true today (verified in `src/webharvest/gate.py` at `5a77d11`):

- `gate` processes `text/html` and `application/xhtml+xml` only.
- Any other declared type is `skipped` with `unsupported_content_type` and `<media type>, not processed` in `detail`. That includes `text/plain`, `text/markdown` and `text/x-markdown`.
- A response with no `Content-Type` goes on to `parse` (unless its body starts with `%PDF-`).

Why it may matter for this project's agents (all **(unverified)** until checked on real URLs):

- Documentation sites publish `llms.txt` / `llms-full.txt`, and some serve a `.md` twin of each page, meant for LLMs.
- Raw files of a repository (a README, a CHANGELOG) are served as `text/plain`.
- Skipping them makes the agent fall back to `curl`, which is the masked-failure path v2 replaces.

Questions to settle:

1. **Which types?** `text/markdown`, `text/x-markdown`, `text/plain`, or only some, and whether by type alone or also by URL suffix (`.md`, `.txt`) when the type is `text/plain`.
2. **What goes on disk?** The body as is, or normalised (line endings, a trailing newline, decoding with the response's charset). Does the frontmatter wrap a document that may already start with its own YAML frontmatter?
3. **Which pipeline stages apply?** No DOM, so no pre-pass, main content, images, metadata reader or loss detector. Decide the `extractor` label (for example `passthrough`), and which frontmatter fields stay empty or are omitted. Does `no_content` apply to an empty body?
4. **Is `text/plain` content or noise?** `robots.txt`, a plain-text error page, or a log dump can also be `text/plain`. Should anything prevent harvesting those, or is the agent's request the filter in `page`?
5. **In `crawl`:** are links in Markdown (or in `llms.txt`) discovered, or is a text page a leaf? This interacts with [ticket 31](31-crawl-discovery.md) and with [19](19-crawl-scope.md).
6. **Contract impact:** is this a minor bump with a `BREAKING CHANGE:` footer (a page that was `skipped` becomes `harvested`), and what does `--help` say about supported types?
7. **Where it lands:** in [24](24-page-end-to-end.md) (if decided before it starts), or a slice of its own after 24.

Done when the Answer fixes the supported types, the output for them and the slice that implements it, and the map's Decisions so far has a line for it.

## Answer

Resolved on 2026-12-16 in a grilling + domain-modeling session with the human, with `/codebase-design` for the flow. Nothing was implemented: the work is [Text pages](35-text-pages.md). Preferring a site's own Markdown over its HTML is a new grilling ticket, [Markdown alternates](36-markdown-alternates.md). "Text page" was added to `CONTEXT.md`. No ADR: every point is reversible, and ADR 0001 stays as dated (the change to its "Per page, in `harvest`" flow is recorded here, approved by the human).

### Facts checked (one GET per URL, 2026-12-16, curl with a browser UA)

| URL | `Content-Type` | Body |
| --- | --- | --- |
| `raw.githubusercontent.com/astral-sh/uv/main/README.md`, `CHANGELOG.md` | `text/plain; charset=utf-8` | Markdown |
| `gitlab.com/gitlab-org/gitlab/-/raw/master/README.md` | `text/plain; charset=utf-8` | Markdown |
| `llms.txt` of `docs.astral.sh/uv`, `docs.anthropic.com` (→ `platform.claude.com/docs`), `svelte.dev`, `vercel.com/docs` (→ `vercel.com/llms.txt`) | `text/plain; charset=utf-8` | Markdown, starting with `# H1` |
| `hono.dev/llms-full.txt` | `text/plain; charset=utf-8` | Markdown, 419 KB |
| `docs.claude.com/en/docs/intro.md` (→ `platform.claude.com/docs/en/home.md`) | `text/markdown; charset=utf-8` | Markdown with its **own YAML frontmatter** (`title`, `url`, `description`) and MDX components (`<HomePage>`) |
| `www.postgresql.org/robots.txt` | `text/plain; charset=UTF-8` | noise |
| `github.com/astral-sh/uv/blob/main/README.md` | `text/html` | already processed |
| `alembic.sqlalchemy.org/en/latest/_sources/tutorial.rst` (Sphinx "Show source") | `text/prs.fallenstein.rst` | reST; skipped as unsupported |

- **Markdown is mostly served as `text/plain`**; only the `.md` twin declared `text/markdown`.
- **Relative links** (grep of link destinations): uv README 3 of 47 (`./STYLE.md#…`, `LICENSE-APACHE`, `LICENSE-MIT`), 5 images, all absolute; GitLab README 3 (`LICENSE`, `doc/install/requirements.md`, `CONTRIBUTING.md`), no images; pg-diff `gh-pages` README, uv `llms.txt` and Claude's `.md` twin 0.
- **`llms.txt` files link to `.md` twins**: uv → `…/getting-started/installation/index.md` (`text/markdown`), Vercel → `vercel.com/docs.md`, Claude → `…/en/home.md`; Svelte to `llms-small/medium/full.txt`.
- **How sites advertise a Markdown alternate** (input for 36): `code.claude.com/docs/en/overview`, `platform.claude.com/docs/en/home` and `vercel.com/docs` have `<link rel="alternate" type="text/markdown">`, answer `URL.md` with `text/markdown`, and answer `Accept: text/markdown` with `text/markdown`. `docs.astral.sh/uv/…/installation/` has none of the three (`.md` suffix 404, negotiation gives HTML). `HttpxFetcher` sends a browser `Accept`, so it never negotiates Markdown today.
- **Friction log** (`database-diff-tools/meta/friction-log.md`): twice (pgmig, pg-diff) the agent fell back to the repo's `.md` files because the HTML harvest lost content.
- **Nothing released**: no git tags, version `0.1.0`, `page` not wired yet (ticket 24 open).
- **(unverified)**: Sphinx's default "Show source" suffix `.rst.txt` served as `text/plain` (Alembic serves `.rst` with its own type).

### Decisions

1. **Types.** `text/plain`, `text/markdown` and `text/x-markdown` are harvested, by media type alone; no URL-suffix rule (the suffix does not tell content from noise: `robots.txt` ends in `.txt`). In `page`, the agent's request is the filter.
   - **Revisit when**, in real runs (friction log or an agent's report): a harvested `text/plain` page turns out to be noise or not readable text that misleads the agent or floods the output (a log, a CSV, a data dump, HTML labelled `text/plain`); or an agent falls back to `curl` for another textual type that is skipped (`application/json`, `text/x-rst`, `text/csv`, `application/xml`).
2. **Decoding and normalisation.** The header's charset, else a BOM (UTF-8/UTF-16), else UTF-8 with `errors="replace"`: the same shared decoding stage as HTML, without the `<meta>` prescan. Then only: strip the BOM, `\r\n`/`\r` → `\n`, end with exactly one newline. Nothing else is rewritten.
3. **Binary body.** A text-typed body with a NUL byte in its first bytes is `skipped` with `unsupported_content_type`, `detail` `<media type>, binary body, not processed` (old servers' `DefaultType text/plain`). The `%PDF-` check runs first and still says `PDF, not processed`.
4. **The document's own frontmatter.** When the body starts with a `---` line closed by a `---` or `...` line, that block is wrapped in a fenced ` ```yaml ` block at the top of the body, so the file has one frontmatter (ours) and the source's stays visible. Rejected: concatenation (the block turns into a setext heading), merging (clashes with our `url`, pollutes a closed field set), stripping (loses information).
5. **Frontmatter and stages.**
   - `extractor`: `passthrough(<media type>)`, e.g. `passthrough(text/plain)` (informative, not stable, per 04).
   - Always: `url`, `final_url`, `http_status`, `fetched_at`, `extractor`, `diagnostics`, `webharvest_version`.
   - `title`: the `title` key of the document's own frontmatter, else the first line when it is an ATX `# …` heading; omitted otherwise. `author`, `date_published`, `date_modified` and `language` are omitted (no reading of other sites' YAML keys, nor `Last-Modified`).
   - `no_content` (`failed`) when the normalised body is empty or whitespace, also when it held only its own frontmatter.
   - Never on this path: pre-pass, main content, converter, loss detector, escalation, render (**also with `--render always`**: the gate decides on the real HTTP response, ADR 0001), `suspected_loss`, `image_evidence`, `rendered`, `render_unavailable`.
6. **Links and images: as served.** Relative links stay relative to `final_url` (verified to resolve for raw files); `--download-images` does not apply and `data:` images are not extracted. Rejected: rewriting destinations to absolute (needs a Markdown parser, changes bytes) and the `ImageSink` path.
   - **Revisit when** an agent loses an image or a relative link of a text page in a real run.
7. **Crawl.**
   - A text page is a **leaf**: no links are discovered from Markdown or `llms.txt` in v2. The agent can `page …/llms.txt`, read it, then `page URL…`. Markdown link discovery moves to [Markdown alternates](36-markdown-alternates.md).
   - **One rule**: a discovered URL that turns out to be a text page is harvested like a requested one, if it is in scope (ticket 19). Known noise (Sphinx sources) is covered by decision 1's trigger, and 19 may exclude paths.
8. **Contract.** Nothing is released, so the slice adds to the contract with no `BREAKING CHANGE:` footer. `--help` says that text and Markdown pages are kept as served, that their links are relative to `final_url`, and that `--download-images` does not apply to them.
9. **Flow** (amends ADR 0001's "Per page, in `harvest`", approved by the human):
   - `gate.py` adds `TEXT_MEDIA_TYPES` to what it lets through, plus the binary-body rule; its interface (`gate(response) -> tuple[Diagnostic, ...]`) is unchanged.
   - Decoding is one shared function over the response's bytes (moved into `src/` by ticket 24); the text path skips the `<meta>` prescan and honours the BOM.
   - New pure module `passthrough.py`: `passthrough(text, media_type) -> Extraction` (normalisation, frontmatter fencing, `title`, `no_content`). It passes the deletion test: without it that logic lands in `harvest`.
   - In `harvest`, after the gate, `media_type` picks the path: a text type → `passthrough` → write; otherwise the HTML path as in the ADR. No `Dom`, discovery or render for text pages. Wayback (32) picks the path by the capture's type.
10. **Agents.** `skills/webharvest/SKILL.md` tells agents to try `page <site>/llms.txt` or a page's `.md` twin first on documentation sites (in slice 35).
11. **Where it lands.** A new slice, [Text pages](35-text-pages.md) (task AFK), blocked by 24 (it needs `OutputDir`, the frontmatter writer and the decoding stage). [Markdown alternates](36-markdown-alternates.md) (grilling) is blocked by 35.

## Comments

**2026-12-18, from the code review of [ticket 35](35-text-pages.md); the human approved both amendments.**

- **Decision 2, amended: a byte order mark wins over the header's charset.** The shared stage already worked this way, and so does the WHATWG Encoding standard's "decode": "For compatibility with deployed content, the byte order mark is more authoritative than anything else" (Living Standard of 16 December 2026, read on 2026-12-18). The two orders differ only when a BOM contradicts the header, and header-first would then give `ï»¿` or U+FFFD and NULs. In a sample of 80 text responses fetched on 2026-12-18 (`llms.txt` files, `.md` twins, raw GitHub files, RFC, Gutenberg and Unicode `.txt` files), the two BOMs found (UTF-8) agreed with their `charset=utf-8`.
- **Decision 3, amended: a NUL byte does not always make a body binary.** A NUL in the first 1445 bytes does not count when the body starts with a byte order mark (UTF-8 or UTF-16), which the MIME Sniffing standard's §7.2 checks first. It also does not count when the `Content-Type` declares a UTF-16 charset, meaning any label the Encoding standard maps to UTF-16LE or UTF-16BE. A browser runs §7.2 only for the four Apache-default `text/plain` values (§5.1, the check-for-apache-bug flag; Living Standard of 2 December 2026, read on 2026-12-18). The sample held no UTF-16 body and no NUL byte.
- **Decision 5, amended: the heading that gives the title.** When the frontmatter has no `title`, the title is the document's first level-1 ATX heading, provided only blank lines and blockquote lines (`>`, up to three spaces of indentation) come before it. It is no longer the heading of the first line only. In the same sample, 5 of 13 `.md` twins had a frontmatter without `title` and then a `> ## Documentation Index` notice before their `# H1`: Mintlify's code.claude.com, modelcontextprotocol.io, Perplexity, Resend and mintlify.com, which share Mintlify's proxy headers. Supabase's twin opens with `> Note for AI agents: …` before its `# H1`. All six got no title before; with the new rule they get it, and no other title in the sample changed. Rejected: the first `# H1` anywhere in the document. It gained Pydantic's `llms.txt` (after a `## Querying This Documentation` section), but it gave curl's README its logo's Markdown as a title, and in a long text it can pick a heading that is not the title. This is not an upstream bug: the Markdown is valid and the title is in its H1. Checked live on 2026-12-18 with `webharvest page` on code.claude.com's overview and Supabase's getting-started twins: titles `Overview` and `Getting Started`.
