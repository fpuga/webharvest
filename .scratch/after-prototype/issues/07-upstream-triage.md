# Triage failures for upstream contribution

Type: grilling
Status: open
Blocked by: —
Label: wayfinder:grilling

> Moved on 2026-12-21 from [harvester-v2](../../harvester-v2/map.md) to [after-prototype](../map.md), by the human's split of that map. It keeps its number; links to other tickets point to harvester-v2 unless they moved too. Its blockers there (05, 15) are resolved.

## Question

For each failure pattern the benchmark exposes in an extractor we keep (trafilatura, markitdown, …): is it a **clear bug**, a **broadly useful improvement** across varied use cases, or **niche** (site-specific markup, our preference)? Check upstream for existing issues/PRs first. Only bug/broad items get a minimal reduced HTML fixture (committed under the fixtures dir) and graduate into draft-issue + HITL-publish tickets; niche items stay as local workarounds.

## Comments

**2026-12-13, candidates found in [Choose the extraction strategy](../../harvester-v2/issues/06-extraction-strategy.md).** Input for the triage, not a decision; v2 depends on none of them.

- **Already filed by the human:** line-numbered code tables (Crayon, Pygments `linenos="table"`) → [adbar/trafilatura#1187](https://github.com/adbar/trafilatura/issues/1187), fix in [PR #1221](https://github.com/adbar/trafilatura/pull/1221), open as of 2026-12-13 with the maintainer's requested change pushed (`277602e`). Do not duplicate.
- **xberg html-to-markdown 3.24.0 drops everything inside a `<form>`** with no error or warning: `html_to_markdown.convert('<body><form><p>Hello world</p></form></body>')` → `''`. ASP.NET pages wrap the whole body in one (`apexsql-diff-product-wayback`: 0 characters). Looks like a clear bug.
- **markitdown 0.1.10, `_CustomMarkdownify.convert_img`** still has the pre-1.x markdownify signature (`convert_as_inline`), so it never receives markdownify 1.x's inline context and always keeps images in table cells. The current behaviour is the useful one; the signature is the bug. Triage whether it is worth a report.
- **htmldate 1.11.0, `find_date(original_date=False)`** returns the published date on both thebuild.com pages, whose JSON-LD `dateModified` and `article:modified_time` give the modified one.
