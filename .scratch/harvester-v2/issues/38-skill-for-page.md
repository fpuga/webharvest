# Skill for `webharvest page`

Type: task (AFK)
Status: resolved
Blocked by: 27, 28, 35
Label: wayfinder:task

> Opened on 2026-12-17 by the human, from [Metadata reader and ISO 8601 dates](26-port-metadata.md) and the open question in the Answer of [`webharvest page` end to end](24-page-end-to-end.md) ("Which ticket updates the skill before the consumers migrate"). Placed after 28 so the skill is written once `page` reports its content diagnostics (images, `suspected_loss`), and before render and crawl so agents can use `page` in real research: several map items wait for real runs (`--scope SELECTOR`, manifest helper subcommands, metadata gaps).

## Question

Turn `skills/webharvest/SKILL.md` from its placeholder into the skill agents use with `webharvest page`.

Read first: `.scratch/harvester-v2/map.md`; `AGENTS.md` ("One topic, one owner": the skill owns when and how agents use webharvest, `--help` owns flags, environment variables, exit codes and output format); `webharvest --help` and `webharvest page --help` as they are when this ticket starts; the Answers of [Output contract](04-output-contract.md), [Body images](27-body-images.md), [Loss detector](28-loss-detector.md) and [Text pages](35-text-pages.md) (which already adds the `llms.txt`/`.md` twin advice); `CONTEXT.md`.

Scope:

- Frontmatter: drop "Pending the output contract; do not use yet" from `description`, which says when to use the skill; stamp `metadata.webharvest-version` with the version it was written against.
- When to use `webharvest page` instead of a plain fetch, and when not (PDFs, pages behind a login).
- How to read a harvest: the manifest as the source of truth, the exit code (`PARTIAL`), the summary, the frontmatter of a page that travels alone into the wiki sources. Link to `--help` for the fields; don't copy them.
- What to do with each diagnostic `page` reports at that point: retry, report, read the images, check the source when `suspected_loss` fires, give up. Only the codes that exist; each later slice adds its own.
- How to install webharvest for the agents that use the skill (today `./scripts/install.sh` links the skill; the CLI on `PATH`, for example `uv tool install --editable .`), without deciding the distribution question the map leaves open.
- Verify by running `webharvest page` on a few corpus URLs, and record what an agent reading only the skill and `--help` would get wrong.

## Comments

**2026-12-17, from [ticket 27](27-body-images.md).** Tell agents to copy `<slug>.images/` together with `<slug>.md` (04, "Images"): the links are relative to the `.md`, and `data:` images are always saved there, with or without `--download-images`. When to pass `--download-images` (to read diagrams or matrices offline, or keep them in the wiki sources) and what to do with `image_download_failed` (the image keeps its absolute URL; read it from the web or report it) belong in the skill; `--help` owns the folder's layout, the flag pair and `WEBHARVEST_DOWNLOAD_IMAGES`. `image_evidence` is not reported yet: [ticket 39](39-image-evidence.md).

**2026-12-17, from [ticket 28](28-loss-detector.md).** `suspected_loss` (harvested) means the Markdown may miss part of the page's main content; its detail lists the signals that fired (`text coverage 0.64; li 123→22`), and `--help` documents them. What an agent should do with it belongs in the skill: read the source page (or its images) for what the signals name before trusting the Markdown, and record the gap. On the corpus, the default pipeline reports it on no page; it fires on converters that drop content.

**2026-12-18, from [ticket 35](35-text-pages.md).** `skills/webharvest/SKILL.md` now has one section, "Documentation sites: try the site's own Markdown first": `page <site>/llms.txt`, read it and `page URL…` for the pages wanted (webharvest follows no link of a text page); a page's `.md` twin, and the HTML page when the twin fails with `http_error`; text pages kept as served, with a pointer to `page --help` for their frontmatter, links and images. Left for 38: everything else in its scope, including the frontmatter's "do not use yet" and the placeholder paragraph, which 35 did not touch. Also worth saying there: `page` harvests any `text/plain` it is given, `robots.txt` included (34 decision 1: the agent's request is the filter), and a text page's relative links are relative to its `final_url`, which the frontmatter records.

## Answer

Done on 2026-12-18, AFK. `skills/webharvest/SKILL.md` is now the skill for `webharvest page` 0.1.0, written against `webharvest --help` and `webharvest page --help` as they were at `897118f`, and checked on live runs (below). No decision in an Answer was reopened, and `--help` was not touched: its gaps are proposals for the human ([below](#proposals-for---help-not-applied)).

### What the skill says

- **Frontmatter**: `description` says when to use it (content kept or cited, structure that must survive, telling a missing page from a blocked one) and when not (a quick question, PDFs, pages behind a login); "Pending the output contract; do not use yet" is gone. `metadata.webharvest-version` stays `"0.1.0"`, the version it was written and run against (`webharvest --version`, `pyproject.toml`).
- **Before you start**: no `webharvest` on `PATH` → ask the human for `uv tool install --editable <clone>` (`install.sh` links the skill, not the CLI); a newer CLI than the stamp → trust `--help`. The distribution question stays open in the map.
- **When to use it, and when not**: PDFs, logins and paywalls, XML/JSON (a `sitemap.xml` included), following links.
- **Run a harvest**: one call per task, a new empty `DIR` per harvest, tens of pages per site (no rate limit or `robots.txt` yet), when to pass `--download-images`.
- **Read a harvest**: exit code → stdout → `manifest.json` as the source of truth, with one `jq` query that lists what needs attention; then the checks a harvested page needs although no diagnostic covers them (`final_url` vs `url`, JavaScript placeholders, images that carry text, the whole page when no main region is marked); copying `<slug>.md` with `<slug>.images/` and keeping the frontmatter.
- **Diagnostics: what to do**: one row per code `page --help` documents (the 11 that `src/` emits: counted with `grep "Code.<NAME>"` outside `diagnostics.py`; the other 8 of the closed list are emitted nowhere yet), with retry / report / read the images / check the source / give up; how to report a failure; archived copies through an explicit Wayback `id_` URL until [32](32-wayback.md) adds `--wayback`. No outcome column and no list of the loss checks: `--help` owns both.
- **Images**: when to pass `--download-images`, and why the folder can exist without it.
- **Documentation sites**: 35's section kept and extended: `llms.txt`'s own instructions (uv asks for `index.md`), `index.md` for a URL that ends in `/`, a page list from the navigation or `sitemap.xml` read with another tool; any text URL is harvested, `robots.txt` included; relative links of a text page resolve against its `final_url`.
- A closing line says the advice was checked on 2026-12-18 and points here, as `AGENTS.md`'s "Verify before documenting" asks.

### The test that 08 #11 asked for

[08](08-scaffolding-decisions.md) #11 asked for "a `cli`-tier test [that] asserts every diagnostic code in the contract appears in the skill". It did not exist. Read as "every code `--help` documents", because the human asked for only the codes `page` emits today, and `--help` documents exactly those: `tests/test_cli.py::TestSkill` reads the codes from `page --help`'s diagnostics table and asserts that the skill names each one in backticks, and names no other code of `Code` in backticks. So a slice that adds a code to `--help` (29, 30, 32, 39) fails the suite until the skill says what to do with it. Checked by mutation: with `` `tls_error` `` unquoted, the first test fails on `tls_error`; with `` `rendered` `` added, the second fails on `rendered`.

### Live runs (2026-12-18, `uv run webharvest page`, not in the suite)

| URL (corpus case or source) | Result | What it showed |
| --- | --- | --- |
| idera `sqlcomparison-toolset` (`idera-sqlcomparison-404`) | failed, `http_error (Not Found)`, 404 | |
| `wiki.idera.com` (`idera-wiki-turnstile`) | failed, `challenge (Cloudflare (cf-mitigated: challenge))`, 403 | |
| quest Toad (`quest-toad-product-waf`) | failed, `challenge (AWS WAF (x-amzn-waf-action: challenge))`, 202 | |
| `pgkit.dev` (`pgkit-dns`) | failed, `dns_error`, `final_url` null | that first run exited 3 with 2 pages harvested |
| Redgate SDC data types (`redgate-sdc-data-types-png`) | harvested, no diagnostic, `main(body)` | the data-types matrix is an alt-less `![](…DataCompareA…)`; nav, footer and a tracking pixel in the Markdown; slug cut at 100 characters |
| postgres.ai lock_timeout (`postgresai-lock-timeout`), with `--download-images` | harvested, 4 images in `<slug>.images/` | the lock-conflicts table is an image, linked locally with its URL as title |
| Redgate pgCompare pricing (`redgate-pgcompare-pricing`), with `--download-images` | harvested, **no diagnostic** | "Loading price/user/year" in every price cell, `01-loading.gif` saved: the JavaScript case, invisible without render |
| xSQL `webframe.html` (`xsql-helpstudio-iframe`) | failed, `no_content` | the content is in the iframes |
| PostgreSQL 17 PDF | skipped, `unsupported_content_type (PDF, not processed)` | |
| `docs.astral.sh/uv/llms.txt` | harvested, `passthrough(text/plain)` | its prose asks for `index.md` on directory URLs |
| `…/uv/concepts/projects/init/index.md` | harvested, `passthrough(text/markdown)` | title `[Creating projects](#creating-projects)`; `init.md` and `init/.md` both 404 |
| `pgmig.readthedocs.io/en/latest/faq.md` | failed, `http_error`, 404 | a site without twins |
| `pgmig.readthedocs.io/sitemap.xml` | skipped, `unsupported_content_type (text/xml, not processed)` | |
| `github.com/settings/profile` | harvested, **no diagnostic** | `final_url` is `github.com/login?return_to=…`: the login page, harvested as if it were the page |
| Wayback `…/web/20240712145119id_/…apexsql…` (`apexsql-kb-cli-switches-wayback`) | harvested, with author and dates | explicit `id_` URLs work; `…/web/2id_/…` redirected to the closest capture, which answered 503 that time |
| local page (`127.0.0.1`), a 404 image and a `data:` PNG, `--download-images` | harvested, `image_download_failed (1 image not saved: HTTP 404 (Not Found))`, exit 0 | the `data:` image saved as `02-image.png`, the failed one kept its URL |
| a second run into the postgres.ai `DIR` | manifest lists only the new run | the earlier run's `.md` files and `.images/` folders stay; the same slug was overwritten |
| `example.com` without a scheme | exit 2, `invalid URL … not an http or https URL`, no `DIR` created | |
| `https://example.com` and `https://example.com/` | two pages, `example.com.md` and `example.com-2.md` | only exact duplicates are harvested once |

`uv tool install --editable .` checked with `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR` in the session scratchpad: `webharvest --version` prints `webharvest 0.1.0` from any directory.

### What an agent reading only the skill and `--help` would get wrong

Before this ticket, with `--help` alone, all of these; with the skill, the first four are warnings it can act on but not detect reliably:

1. **A JavaScript-built page passes as complete.** pgCompare pricing is harvested with no diagnostic and placeholder prices. The skill tells the agent to look for placeholders; [29](29-render-escalation.md)'s escalation is the fix.
2. **Evidence in an image passes as absent.** Redgate's data-types matrix is an alt-less image and nothing flags it. The skill tells the agent to read such images; [39](39-image-evidence.md) is the fix.
3. **A login page passes as the page.** GitHub's settings page is harvested as its sign-in page with no diagnostic; only `final_url` shows it. The skill says to compare `final_url` with `url`. See the proposal below.
4. **A reused `DIR` mixes runs.** Files the new manifest does not list stay beside the new ones, and `--help` does not say so. The skill says to use a new `DIR`; the fact belongs in `--help`.
5. **Computing a file's name from `final_url`** fails on long URLs: the slug is cut at `SLUG_MAX_CHARS` (`output.py`), which `--help` does not say. The skill always sends the agent to the manifest's file.
6. **The `.md` twin of a directory URL**: appending `.md` to `…/init/` gives `…/init/.md`, a 404. The skill now says `index.md`.
7. **`page <site>/sitemap.xml`** is skipped as `text/xml`: the skill says to read it with another tool.
8. **✓ and ✗ in a table** are webharvest's reading of check-mark icons (`prepass.py`, decided in 04), not the page's text; `--help` does not say so.
9. **A text page's title** can hold Markdown (`[Creating projects](#creating-projects)` from uv's `# [Creating projects](#creating-projects)`). `--help` says the heading "gives the title", without saying it is kept as written.

### Proposals for `--help` (not applied)

Each one documents what `page` already does; none changes behaviour. They change what `--help` documents, so they wait for the human:

1. Under `<slug>.md`: "<slug> is cut to 100 characters" (the constant interpolated, like `MAX_PAGE_LINES`).
2. Under `output, in --out-dir DIR`: "DIR may already hold files: manifest.json lists only this run's pages, a page's files replace any of the same name, and other files are left as they are."
3. Under `<slug>.md`: "An icon the page uses as a check mark is written as ✓ or ✗" (04's "Check marks"), or wherever the human prefers.
4. Text page title: either document "the heading's text as written" or strip its inline Markdown in `passthrough` (a behaviour change, for 36 or 40).
5. For the map's fog, not `--help`: a harvested page whose `final_url` lands on a login page shows nothing in the manifest. A diagnostic for it would be a contract change; real runs should say whether it happens often enough.

### Verification

- `./scripts/format.sh --quiet` and `./scripts/lint.sh`: clean (markdownlint and prettier over the skill included).
- `./scripts/test.sh`: 909 passed (907 before the two `TestSkill` tests), coverage of `src/webharvest` 100 %; the one warning (urllib3 without PySocks) is there before the change too.

### Changes the ticket did not ask for

- `tests/test_cli.py::TestSkill`, the test 08 #11 asked for, read as "the codes `--help` documents".
- `README.md`: "Its content is written after the output contract" replaced with where the CLI goes on `PATH`. The rest of the README is stale since 24 (status "scaffolding", Usage, Output "pending"): left for the human.
- The skill's archived-copies advice (explicit Wayback `id_` URLs) and its warning about the missing rate limit and `robots.txt`, which [32](32-wayback.md) and [30](30-politeness-robots.md) replace in their own commits.

## Comments

**2026-12-18, after the resolution.** The human approved proposals 1 to 3 for `--help` and, for 4, documenting only. Both help texts now say: `<slug>` is cut to `SLUG_MAX_CHARS` characters (interpolated); an empty table cell or icon whose class reads as a check mark or a cross is written as `prepass.YES` or `prepass.NO` (interpolated); a text page's heading title is "its text as written, Markdown included"; and "DIR may already hold files: manifest.json lists only this run's pages, a page's files replace those of the same name, and other files are kept." Each fact has a `cli` test in `TestHelp`. Two behaviour tests were added, as the documented behaviour had none: `test_harvest.py::TestOutputDirectory::test_a_second_run_replaces_its_own_files_and_keeps_the_others` and `test_passthrough.py::TestTitle::test_the_heading_text_is_kept_as_written` (both pass without code changes). No `BREAKING CHANGE:` footer: nothing `page` does changed. Proposal 5 (a login redirect) stays a candidate for the map's fog after real runs.

The skill was then reviewed with `/writing-great-skills` at the human's request:
- It is now five steps (choose, run, read, act on each diagnostic, keep), each ending on a **Done when** criterion. Step 4's criterion is exhaustive: every requested URL ends used, used with a recorded gap, replaced, or reported.
- The diagnostics table sorts failures into three leading words, *transient* (retry once), *permanent* (replace or report) and *blocked* (accept the block), instead of restating the retry rule row by row.
- The documentation-site section moved into step 1, because it decides what to harvest. Its heading is unchanged.
- `--download-images` and "does not render yet" are each said once now.
- The reused-`DIR` fact now points to `--help`, its new owner.
- The description is pruned to its triggers, with a reach clause for other skills.
- No-ops were dropped: "skip the site's furniture", "with its scheme".

**2026-12-18, code review** (`/code-review` from `897118f` included, Standards and Spec axes). Fixed:
- The skill's last line no longer points to this ticket: a shipped skill cannot link to `.scratch/`, which is not documentation and is not installed with it. It now says only when it was checked and against which version.
- The skill no longer repeats facts that `--help` owns: what a reused `DIR` keeps, what the exit code and stdout contain, what a diagnostic's detail names, and how a text page's relative links stay. It keeps the advice and links to `--help`.
- Exit 2 had no advice, and with it step 2's "Done when" could not be met. Now: read stderr, fix the call and run it again.
- The `http_error` row sorted only some statuses. Now: 401, 403 or 451 blocked; 408, 429 and 5xx transient; any other 4xx permanent.
- `TestHelp::test_documents_the_check_marks` now asserts the documented sentence with `prepass.YES`/`NO` interpolated, not just the two glyphs. `_documented_codes` asserts the table is found, so both `TestSkill` tests are guarded.
- In `passthrough._heading_title`, `first_line` was renamed `first_unquoted_line`. `test_a_frontmatter_without_title_and_a_notice_before_the_heading` was renamed after its result.

Not changed:
- The Answer's "one row per code": `connect_timeout` and `read_timeout` share a row since the `/writing-great-skills` review, and `TestSkill` checks code names, not rows.
- Claims not backed by the live runs (the Wayback `available` API, "503 when busy", retry kinds): the human chose not to mark them for this ticket.
- `897118f` has no `BREAKING CHANGE:` footer, although it fills titles that were empty before; the human approved it in 34, and the commit stays as it is.

The review also found that a page harvested again keeps the earlier run's images in its `<slug>.images/` folder (`mkdir(exist_ok=True)` in `DirectoryImageSink`). I reproduced it on a local page. The human wants a ticket for it: [41](41-reused-output-dir.md).
