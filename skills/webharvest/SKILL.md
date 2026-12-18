---
name: webharvest
description: Harvest known web pages as faithful Markdown files, with a manifest that says, page by page, whether the content was really obtained and what it may be missing. Use when web content goes into files you keep or cite (wiki sources, research notes), when tables, lists, code or images must survive, or when you must tell a missing page from a blocked one. Not for a quick question about a page, PDFs, or pages behind a login.
metadata:
  webharvest-version: "0.1.0"
---

# webharvest

`webharvest page URL… --out-dir DIR` fetches each URL, converts its main content to Markdown, and writes one `<slug>.md` per page plus `manifest.json`, the record of every URL's outcome and diagnostics. It follows no link.

This skill says when to use it and what to do with what it reports. `webharvest --help` and `webharvest page --help` own the rest: flags, environment variables, exit codes, the manifest's fields, the frontmatter, the files' names and what each diagnostic means. Read them before your first harvest.

## Before you start

- `command -v webharvest` finds nothing: the CLI is not installed. Ask the human to install it from a clone of its repository with `uv tool install --editable <clone>`. Its `./scripts/install.sh` links this skill, not the CLI.
- `webharvest --version` newer than this skill's `webharvest-version`: trust `--help` where the two disagree.

## When to use it, and when not

Use it instead of your fetch tool when:

- the content goes into a file someone will read later (a wiki source, a citation). A summary from a fetch tool is not a source.
- the page's structure carries facts: comparison tables, check-mark matrices, option lists, code blocks, diagrams.
- you need to know why a page could not be read: a 404, a dead domain and an anti-bot challenge are different findings.

Use something else for:

- **a quick question about a page** you will not keep: your fetch tool is enough.
- **PDFs**: skipped. Download the file and read it with a PDF tool.
- **pages behind a login or a paywall**: webharvest has no way to log in. You get an error, or worse, the login page harvested as if it were the page (see [Check every harvested page](#check-every-harvested-page)). Ask the human for the content.
- **XML, JSON and other data**: skipped. A `sitemap.xml` too: read it with your fetch tool and pass the page URLs it lists to `webharvest page`.
- **following links**: `page` harvests exactly the URLs you give. For a documentation site, see [Documentation sites](#documentation-sites-try-the-sites-own-markdown-first).

## Run a harvest

```bash
webharvest page URL… --out-dir DIR
```

- Give every URL of one task in one call, with its scheme (`https://`).
- Use a new, empty `DIR` for each harvest. A reused one mixes runs: the earlier run's files stay, its new `manifest.json` lists only the last run, and a page with the same slug overwrites the earlier one.
- webharvest does not yet wait between requests to one host or read `robots.txt`: keep a call to tens of pages per site, not hundreds.
- Pass `--download-images` when you need to look at the images (diagrams, screenshots, matrices drawn as pictures) or keep them with the page; see [Images](#images).

## Read a harvest

1. **The exit code** tells you only whether every URL you asked for was harvested, some were, or none. A harvested page with diagnostics does not change it. Read the manifest whatever the code; `--help` lists the codes.
2. **stdout** is a short summary for a first look: failures first, then pages with diagnostics. It is capped; it is not the record.
3. **`DIR/manifest.json`** is the source of truth: one record per URL, with its outcome, its diagnostics and its file. Decide from it, not from the files you see in `DIR`. To list what needs attention:

   ```bash
   jq -r '.pages[] | select(.outcome != "harvested" or (.diagnostics | length) > 0)
          | [.outcome, .url, (.diagnostics | map(.code + ": " + .detail) | join("; "))] | @tsv' DIR/manifest.json
   ```

4. **Each harvested page**: read the checks below, then the diagnostics.

### Check every harvested page

A harvested page with no diagnostic is not proof that you have the content. Before you use one:

- **Compare `final_url` with `url`.** A redirect to a login page, the site's home page or another language means you harvested something else. A login page is harvested with no diagnostic: GitHub's `/settings/profile` gives its sign-in page.
- **Look for content that JavaScript would have filled.** webharvest does not render pages yet. Placeholders such as "Loading…", empty price cells or a page much shorter than the site shows mean the static HTML lacked the content. No diagnostic flags it. Report it, and read the page in a browser if the human can.
- **Look at the images that carry text.** No diagnostic flags evidence drawn as an image yet. An image with an empty alt (`![](…)`) inside the content, next to text such as "the table below", may be the table itself. Read it (pass `--download-images` to read it from disk) before you conclude the page lacks the fact.
- **Skip the site's furniture.** When a page marks no main region, the Markdown is the whole page: navigation, footer and tracking images included.

### Keep a page

To put a page into wiki sources or notes, copy `<slug>.md` **together with its `<slug>.images/` folder** when it has one: the image links are relative to the `.md`. Keep the frontmatter: it records where and when the page was fetched, and its diagnostics, for whoever reads the file without the manifest.

## Diagnostics: what to do

`--help` says what each code means, with which outcome, and what its detail holds. Act on every diagnostic of a harvested page too: its file exists but may be incomplete.

| Code                              | What to do                                                                                                                                                                                                                                                                                                                                                        |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dns_error`                       | Check the URL for a typo. Otherwise the domain is gone: look for an archived copy ([below](#archived-copies)) and report the dead domain.                                                                                                                                                                                                                         |
| `connect_timeout`, `read_timeout` | Retry once, later, in a call of its own. Fails again: report the site as unreachable.                                                                                                                                                                                                                                                                             |
| `connection_error`                | Read the detail. A redirect loop or a refused connection does not fix itself: report it. A reset: retry once.                                                                                                                                                                                                                                                     |
| `tls_error`                       | Report it. Do not fetch the page with certificate checks turned off.                                                                                                                                                                                                                                                                                              |
| `http_error`                      | Read `http_status` in the manifest and the detail. 404 or 410: the page moved or is gone. Look for its new URL on the site, or an archived copy. 401 or 403: a login or a block; report it. 429 or 503 with a `Retry-After` in the detail: wait that long, then retry once. Other 5xx: retry once later. The `.md` twin of a page: harvest the HTML page instead. |
| `challenge`                       | An anti-bot wall (the detail names the vendor). Never try to get past it: no retries in a loop, no other user agent, no solver. Report the page as **blocked, not missing**, then try an archived copy or ask the human for the content.                                                                                                                          |
| `no_content`                      | The server answered, but no text came out. Usually the content lives in frames, or JavaScript builds it. Look at the HTML (`curl -sL URL`): harvest the `src` of each `<frame>` or `<iframe>`. If it is a JavaScript application, report it: webharvest does not render pages yet.                                                                                |
| `unsupported_content_type`        | The detail names the type. A PDF: read it with a PDF tool. XML or JSON: read it with your fetch tool. A text type with a binary body: it is not text; report it.                                                                                                                                                                                                  |
| `image_download_failed`           | The detail says how many images failed and why. Those images keep their web URL in the Markdown: read them from the web if they matter, or record that they are missing. A `data:` image that could not be decoded is lost: record it.                                                                                                                            |
| `suspected_loss`                  | The Markdown may miss part of the main content; the detail names the failed checks. Read the source page, or its images, for what they name before you trust the Markdown, and record the gap next to the page.                                                                                                                                                   |

When you report failures, give the code, the detail and `http_status`: "blocked by Cloudflare" and "404" lead the human to different fixes.

### Archived copies

For a page that is gone (`dns_error`, 404, 410) or blocked (`challenge`), look for a capture in the Wayback Machine: `curl -s "https://archive.org/wayback/available?url=URL"` gives the closest one's URL and timestamp, or no capture at all. Harvest it with `id_` after the timestamp, which serves the archived page without the Wayback banner:

```bash
webharvest page "https://web.archive.org/web/20240712145119id_/https://knowledgebase.apexsql.com/apexsql-diff-command-line-interface-cli-switches/" --out-dir DIR
```

Say that the content is archived, and from when: the timestamp is in `final_url`. archive.org also answers 503 when it is busy: wait and retry once.

## Images

Pass `--download-images` when you will read the images (diagrams, screenshots, matrices drawn as pictures) without the web, or keep them with the page in the wiki sources. Leave it off when you only need the text: it costs one request per image, tracking pixels included. `<slug>.images/` can exist without it, because inline `data:` images are always saved there: copy it with the page either way.

## Documentation sites: try the site's own Markdown first

Many documentation sites publish Markdown for LLMs. Before harvesting their HTML pages:

1. Try `webharvest page <site>/llms.txt`. It is an index of the site's pages, often linking to a Markdown twin of each one. Read it, pick the pages you need, and harvest them with `webharvest page URL…`. webharvest does not follow its links itself. Read its prose too: some sites say there how to ask for their Markdown (uv's asks for `index.md` on directory URLs).
2. For a single page, try the page's `.md` twin: its URL with `.md` appended (`…/docs/intro` → `…/docs/intro.md`), or `index.md` appended when the URL ends in `/` (`…/projects/init/` → `…/projects/init/index.md`). Not every site has one. When the twin fails with `http_error`, harvest the HTML page.
3. Without `llms.txt` or twins, list the pages you need from the site's navigation or its `sitemap.xml` (read with your fetch tool) and pass them to one `webharvest page` call.

Plain-text and Markdown responses are text pages, kept as served instead of extracted from HTML: `webharvest page --help` says what that means for their frontmatter, links and images. Two consequences:

- `page` harvests any plain-text or Markdown URL you give it, `robots.txt` included: only ask for the files you want.
- A text page's relative links stay as the site wrote them. Resolve them against the `final_url` in its frontmatter before you follow them, and before you move the file.

---

The advice above was checked by running `webharvest page` 0.1.0 on real sites on 2026-12-18; the runs are recorded in the Answer of ticket 38 (`.scratch/harvester-v2/issues/38-skill-for-page.md` in the webharvest repository).
