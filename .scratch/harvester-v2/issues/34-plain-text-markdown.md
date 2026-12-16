# Plain-text and Markdown responses

Type: grilling
Status: open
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
