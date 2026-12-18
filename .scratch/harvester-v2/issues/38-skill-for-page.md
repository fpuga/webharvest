# Skill for `webharvest page`

Type: task (AFK)
Status: open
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
