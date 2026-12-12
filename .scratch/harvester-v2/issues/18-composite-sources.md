# Harvesting composite sources and the output layout

Type: grilling
Status: open
Blocked by: 04
Label: wayfinder:grilling

## Question

> Opened on 2026-12-12 during [Output contract of the webharvest CLI](04-output-contract.md). Work it **after real runs** of a working `page`/`crawl` on real ingestions, not on paper.

How should an agent harvest a source that is more than one page or one doc tree, and what does that require from webharvest?

Start by **enumerating the combinations** of source shapes that real ingestions meet (the human has more than the two below), then decide per shape. Known so far:

- An **article inside a series**: harvest only the article, the whole series, or the article plus the series index?
- A **tool** that is a code repository + a promotional website + a documentation site: one `--out-dir` or several, one call or several, and how the agent keeps track of what belongs to what.

Decide what the shipped skill (`skills/webharvest/SKILL.md`, owner of "when and how agents use it") prescribes for each case, and whether the output layout fixed in 04 (flat `<slug>.md` + `<slug>.images/` + `manifest.json` in one `--out-dir`) should become **one directory per URL** or another shape. What gets written into the wiki is `wiki-ingest`'s concern in `database-diff-tools` (read-only from here); bring proposals for it to the consumer migration.
