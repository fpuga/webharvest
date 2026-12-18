---
name: webharvest
description: Harvest web pages and documentation trees as faithful Markdown with explicit diagnostics. Pending the output contract; do not use yet.
metadata:
  webharvest-version: "0.1.0"
---

# webharvest

Pending the output contract ([ticket 04](../../.scratch/harvester-v2/issues/04-output-contract.md)). This skill will hold the judgment: when to use `webharvest`, how to harvest a documentation tree, and what to do with each diagnostic. `webharvest --help` stays the reference for flags, environment variables, exit codes and the output format.

## Documentation sites: try the site's own Markdown first

Many documentation sites publish Markdown for LLMs. Before harvesting their HTML pages:

1. Try `webharvest page <site>/llms.txt`. It is an index of the site's pages, often linking to a Markdown twin of each one. Read it, pick the pages you need, and harvest them with `webharvest page URL…`. webharvest does not follow its links itself.
2. For a single page, try the page's `.md` twin: its URL with `.md` appended (`…/docs/intro` → `…/docs/intro.md`). Not every site has one. When the twin fails with `http_error`, harvest the HTML page.

Plain-text and Markdown responses are text pages, kept as served instead of extracted from HTML: `webharvest page --help` says what that means for their frontmatter, links and images.
