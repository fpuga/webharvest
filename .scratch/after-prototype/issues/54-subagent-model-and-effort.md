# Which model and effort the harvesting subagents use

Type: grilling (HITL)
Status: open
Blocked by: —
Label: wayfinder:grilling

> Opened on 2026-12-22 by the human, from [Migrate the deep-research skill to webharvest](../../harvester-v2/issues/51-migrate-deep-research.md).

## Question

Should `deep-research`, `wiki-ingest` and `wiki-backfill` ask for a model or an effort level for their subagents, and which?

Today they say nothing, so a subagent runs on the main session's model and effort, which is the default of both harnesses in use (Antigravity, Claude Code). Until 51 they always asked for `flash`.

Read first: [`research/51-portable-subagents.md`](../../harvester-v2/research/51-portable-subagents.md), "Which model, and which effort", with its sources. In short:

- Effort governs how many files a model reads and how much it verifies. The human has seen low effort make models lazy at following references and at detecting and correcting ingestion problems.
- Antigravity takes a tier (`inherit`, `flash`, `pro`), whose model Google changes, and no effort per subagent. Claude Code takes both per call; on another model than the session's, the session's effort does not apply.
- No source compares the same ingestion on an inherited and a cheaper model.

Options seen, none chosen: inherit with a minimum effort; a cheaper model only for `wiki-backfill`, which checks one fact per tool; a mid-tier model at high effort everywhere.

**Trigger**: real runs that exhaust the quota, or that come back incomplete. Evidence worth collecting: the same source ingested twice, inherited and cheaper, comparing references followed, gaps detected and quota spent.
