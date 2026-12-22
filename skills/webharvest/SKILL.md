---
name: webharvest
description: Harvest web pages, or a documentation tree, into Markdown source files, with a manifest that says page by page what was obtained and what may be missing. Use when web content must be kept or cited (wiki sources, research notes), when its tables, lists, code or images must survive, when a failed page must be told apart as missing or blocked, or when another skill needs web pages as sources. Not for PDFs, pages behind a login, or a quick look at a page.
license: Apache-2.0
metadata:
  webharvest-version: "0.2.0a1"
---

# webharvest

`webharvest page URL… --out-dir DIR` fetches each URL, converts its main content to Markdown and writes one `<slug>.md` per page plus `manifest.json`, the record of every URL's outcome and diagnostics. It follows no link. `webharvest crawl URL --out-dir DIR` does the same for a documentation tree: the URL and the pages it leads to inside its directory.

This skill says when to harvest and what to do with the result. webharvest's own help owns the rest: `webharvest page --help` and `webharvest crawl --help` say how to call them and what its exit codes mean, and names the topics, read with `webharvest help <topic>`, that say how to read a result. Read it before your first harvest.

## Before you start

- `command -v webharvest` finds nothing: ask the human to install the CLI from its repository: `uv tool install git+https://github.com/fpuga/webharvest`, or `uv tool install --editable <clone>` from a clone. Its `./scripts/install.sh` links this skill, not the CLI.
- `webharvest --version` is newer than this skill's `webharvest-version`: where the two disagree, webharvest's help is right.

## 1. Choose what to harvest

Harvest when the content goes into a file someone reads later (a summary from a fetch tool is not a source), when the page's structure carries facts (comparison tables, check-mark matrices, option lists, code, diagrams), or when you must know why a page could not be read.

Use another tool for a quick question about a page, PDFs (a PDF tool), XML or JSON (your fetch tool), and pages behind a login or a paywall (webharvest cannot log in; ask the human for the content).

### Documentation sites: try the site's own Markdown first

Many documentation sites publish Markdown for LLMs. Before harvesting their HTML pages:

1. Try `webharvest page <site>/llms.txt`. It is an index of the site's pages, often linking to a Markdown twin of each one. Read it, including its prose, which may say how to ask for the site's Markdown (uv's asks for `index.md` on directory URLs), and pick the pages you need.
2. For a page without such an index, try its `.md` twin: its URL with `.md` appended (`…/docs/intro` → `…/docs/intro.md`), or `index.md` when the URL ends in `/` (`…/projects/init/` → `…/projects/init/index.md`). When the twin fails with `http_error`, use the HTML page.
3. Without `llms.txt` or twins, crawl the tree's HTML (below).

Plain-text and Markdown responses are text pages, kept as served: `webharvest help text-pages` says what that means for their frontmatter, links and images. `page` harvests any such URL it is given, `robots.txt` included, so ask only for the files you want.

### A whole tree: crawl it

Use `webharvest crawl` when you need a documentation tree, or most of it, and the site offers no Markdown for it. Give it the tree's root page as the seed: it follows the links, frames and iframes of each page, and reads the host's sitemaps, but only inside the seed's directory (`crawl --help` says exactly what the crawl scope is). A seed deep in the tree crawls only its branch: pass `--prefix` with the tree's root to widen it, or to narrow it to one section. For a few pages, `page` with their URLs is faster and harvests nothing you did not ask for.

**Done when** you hold the list of URLs to harvest, each in the best form the site offers, or the seed of the tree to crawl.

## 2. Run the harvest

```bash
webharvest page URL… --out-dir DIR
webharvest crawl URL --out-dir DIR [--max-pages N]
```

- Put every URL of the task in one call, into a new `DIR`: webharvest refuses one that already holds files (`webharvest help output`), so a second call, or a run again after a failure or an interruption, needs another `DIR`.
- webharvest reads each site's `robots.txt` and waits between requests to one host, so a call with many pages or images of one site takes minutes: give your command a long enough timeout. A crawl fetches up to `--max-pages` pages (`webharvest crawl --help` gives the default), each in its host's turn, and a render takes seconds more.
- A crawl stops at `--max-pages`. Raise it when you know the tree is larger, within what your command's timeout allows; to decide after a crawl that stopped, see `max_pages_reached` in step 4.
- A crawl reads the links of each page as served, or as rendered when webharvest renders the page, so it misses what only JavaScript links to. When a crawl brings back a handful of pages from a tree you know to be large, or when you need the whole tree of a site whose navigation menu JavaScript builds, run it again with `--render always` into a new `DIR`: on Red Gate's `/sdc` docs a static crawl found 70 pages and a rendered one more than 90. Each page then takes seconds more.
- webharvest loads a page in Chrome when its static HTML looks like it needs JavaScript (`--render auto`, the default). Pass `--render always` for pages you know JavaScript fills, such as pricing, ordering or product configurators; signals miss some of them. Chrome must be installed; `WEBHARVEST_CHROME` points to one webharvest does not find.
- Pass `--wayback` when an archived copy is better than nothing: pages that may be gone, moved or blocked, such as the sources of an old article. A page that fails, or that the site's `robots.txt` forbids, is then harvested from its latest capture in the Wayback Machine. Requests to archive.org are spaced further apart than to other sites, so each page that falls back adds seconds.
- Pass `--download-images` when you will look at the images (diagrams, screenshots, matrices drawn as pictures) or keep them with the page. Without it, images stay links to the web, which is enough when you need only the text.

Exit 2 means the call itself failed (`--help` lists why): read stderr, fix the call and run it again.

**Done when** `DIR/manifest.json` exists and lists every URL you gave, or a crawl's seed and the URLs it discovered.

## 3. Read the harvest

- **The exit code** is not the verdict: a run that exits 0 can still hold pages with diagnostics. In a crawl, a discovered URL that failed counts too (`webharvest crawl --help` lists the exit codes), so a crawl that harvested its whole tree can still exit as a partial harvest: for one dead link, for a page `robots.txt` forbids when `--wayback` finds no capture for it, or for a seed that is only frames, whose content lives in its `<frame>` or `<iframe>` documents, which fails with `no_content` while the crawl harvests the frames and the pages they link to.
- **stdout** is a first look, not the record. It collapses the discovered URLs skipped for one reason into a line.
- **`DIR/manifest.json`** is the source of truth: decide from it, not from the files in `DIR`. What needs attention:

  ```bash
  jq -r '.pages[] | select(.outcome != "harvested" or (.diagnostics | length) > 0)
         | [.outcome, .url, (.diagnostics | map(.code + ": " + .detail) | join("; "))] | @tsv' DIR/manifest.json
  ```

In a crawl, each record's `origin` says how its URL was found: `requested` for the seed, `link`, `iframe` or `sitemap` for the rest. A tree you know to be large with few `harvested` records, or none but the seed, was not reached: see step 2 on JavaScript navigation.

A harvested page with no diagnostic is a claim, not proof. Check each one for what no diagnostic covers yet:

- **`final_url` against `url`.** A redirect to a login page, the home page or another language means you harvested something else. GitHub's `/settings/profile` is harvested, clean, as its sign-in page.
- **Content JavaScript would have filled.** On a page without `rendered`, "Loading…" placeholders, empty price cells or a page much shorter than the site shows mean the static HTML lacked the content: harvest it again with `--render always`, in a call of its own into another `DIR`. Still missing after a render, it is a gap (step 4).
- **Pages from the Wayback Machine** (`wayback` among their diagnostics) hold the capture's content, as old as its `captured_at`: say the content is archived and when it was captured, and cite `wayback_url` with the page's `url`. Its `final_url` and `http_status` still describe the live site. Its links and images on the same site point into the Wayback Machine, so they work while the site is gone; links to other sites point to the live web.
- **Images that carry text.** An image with an empty alt (`![](…)`) next to text such as "the table below" may be the table itself. Read it before you conclude the page lacks the fact.
- **Metadata the frontmatter lacks.** No `author`, `date_published` or `date_modified` means webharvest found none, not that the page has none. When you will cite the page, look for the field in its text before you record it as unknown; if it is there, note it (step 6).

**Done when** every record in the manifest is read and every harvested page is checked.

## 4. Act on each diagnostic

Sort each failure into one of three kinds:

- **transient**: retry it once, in a call of its own, after a pause (the `Retry-After` of the detail when there is one). A detail ending `retried once after N s` means webharvest already waited that long once: pause longer.
- **permanent**: look for a replacement (the page's new URL on the site, an [archived copy](#archived-copies), the HTML page of a failed twin, the frames of a frame page) or report it.
- **blocked**: accept the block. Report the page as blocked, not missing, then try an [archived copy](#archived-copies) or ask the human for the content. Never try to get past the block: no retry loop, no other user agent, no solver.

When the run was not clean, an exit code other than 0 or a page with diagnostics, read `webharvest help diagnostics` before acting: it says what each code means and what its detail holds.

| Code                              | What to do                                                                                                                                                                                                                                                                                     |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dns_error`                       | A typo in the URL, or permanent: the domain is gone.                                                                                                                                                                                                                                           |
| `connect_timeout`, `read_timeout` | Transient; failing twice makes it permanent (unreachable).                                                                                                                                                                                                                                     |
| `connection_error`                | A reset is transient; a refused connection or a redirect loop is permanent.                                                                                                                                                                                                                    |
| `tls_error`                       | Permanent: report it as the site's certificate problem, and keep certificate checks on in every tool.                                                                                                                                                                                          |
| `http_error`                      | By `http_status`: 401, 403 or 451 blocked; 408, 429 and 5xx transient; any other 4xx (404, 410…) permanent.                                                                                                                                                                                    |
| `challenge`                       | Blocked.                                                                                                                                                                                                                                                                                       |
| `robots_disallowed`               | Blocked by the site's rules: never fetch the page with another tool; an [archived copy](#archived-copies) is allowed. A detail saying `robots.txt` answered a 5xx status is transient.                                                                                                         |
| `no_content`                      | Look at the HTML (`curl -sL URL`): harvest the `src` of each `<frame>` or `<iframe>`. Without `rendered`, try `--render always`; with it, report the gap.                                                                                                                                      |
| `unsupported_content_type`        | A PDF goes to a PDF tool, XML or JSON to your fetch tool; a binary body typed as text is permanent.                                                                                                                                                                                            |
| `max_pages_reached`               | Not fetched: the crawl stopped at `--max-pages`. Read these URLs and decide by the task: a few pages you need → `webharvest page URL…` into a new `DIR`; the whole tree → the same `crawl` with a larger `--max-pages` into a new `DIR`. Ask the human first before a `--max-pages` above 200. |
| `duplicate`                       | Nothing to do: the URL led to a page this crawl already harvested, whose `url` the detail names.                                                                                                                                                                                               |
| `image_download_failed`           | Those images keep their web URL: read them from the web if they matter, else record them as missing. A `data:` image that could not be decoded is lost.                                                                                                                                        |
| `suspected_loss`                  | Read the source page, or its images, for what the detail names before you trust the Markdown, and record the gap next to the page.                                                                                                                                                             |
| `rendered`                        | The content is the page after its JavaScript ran. A detail saying the network was still busy means content arriving later may be missing: check it.                                                                                                                                            |
| `render_unavailable`              | Harvested: no Chrome could run, so the static HTML was used: check it for JavaScript gaps (step 3), and ask the human for Chrome when the page needs it. Failed: with `--render always`, Chrome did not start: report the detail to the human.                                                 |
| `render_error`                    | Failed: transient once; failing twice, harvest with `--render never` for the static content. Harvested: the static content was kept, so check it for JavaScript gaps (step 3).                                                                                                                 |
| `wayback`                         | Harvested from the Wayback Machine: the codes before it say why the live page was not used. Read the page as archived (step 3).                                                                                                                                                                |
| `wayback_unavailable`             | No archived copy either: report the page with the codes before it. Worth one retry later, in a call of its own, when the detail starts `archive.org lookup:` with a transient code, or says `no capture`: archive.org sometimes names no capture for a page it has.                            |

A report gives the URL, the code, the detail and `http_status`: "blocked by Cloudflare" and "404" lead the human to different fixes.

### Archived copies

Harvest the failed or blocked pages again with `--wayback`, in a call of their own into another `DIR`, or pass it from the start when you expect dead pages. webharvest takes the latest capture only: for an older one, ask the human.

**Done when** every URL you asked for ends in exactly one state: used, used with a recorded gap, replaced, or reported.

## 5. Keep the pages

- Copy `<slug>.md` **together with its `<slug>.images/` folder** when it has one: the image links are relative to the `.md`, and the folder can exist without `--download-images`.
- Keep the frontmatter: it tells whoever reads the file without the manifest where and when the page was fetched, and its diagnostics.
- Resolve a text page's relative links against its `final_url` before you follow them or move the file.

**Done when** every kept page has its file, its images and its frontmatter, and every gap recorded in step 4 sits next to its page.

## 6. Note what webharvest got wrong

webharvest is a prototype that changes with what its users run into, and its maintainers see only what you write down. Note it when you meet any of these:

- a diagnostic that did not match what happened, or a clean page that turned out incomplete or another page (the checks of step 3: a login or paywall page, content JavaScript would have filled, a fact only an image carried);
- content you had to get or fix with another tool (curl, another converter, editing the `.md`), including a metadata field the page shows and the frontmatter lacks;
- help or this skill saying something the tool did not do, or not saying what to do;
- a harvest that ran out of your command's timeout, took far longer than expected, or had to be run again whole;
- a crawl that fell short: pages of the tree you found later that it did not reach, a crawl you repeated because it stopped at `--max-pages`, levels deeper than you needed bringing noise, sibling versions or sections it wandered into, the same page under two URLs;
- something you needed that webharvest does not offer (a Wayback capture older than the latest, one element of the page only, a question about `manifest.json` that `jq` made hard).

Where: when the repository you work in keeps a friction log (`meta/friction-log.md`, or one its `AGENTS.md` names), append an entry there in its own format, without interrupting the human's task. Otherwise, put it in your final report. Never write into webharvest's repository, and never open an issue for it.

What: a title starting `webharvest:`, then enough to reproduce it without you:

- the task you were doing, `webharvest --version` and the exact command;
- the URL and, from `manifest.json`, its `outcome`, `final_url`, `http_status` and diagnostics with their details, and the exit code;
- what you expected, what you got, and what you did instead.

**Done when** every case above that you met is in the friction log or your final report.

---

Checked on 2026-12-18 by running `webharvest page` 0.1.0 on real sites, and on 2026-12-20 for the render; `--wayback` on 2026-12-20; `webharvest crawl` on 2026-12-20 on the five documentation trees of webharvest's corpus.
