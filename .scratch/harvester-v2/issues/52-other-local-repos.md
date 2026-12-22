# What the consumer migration means for the human's other repositories

Type: grilling (HITL)
Status: open
Blocked by: 50, 51
Label: wayfinder:grilling

> Opened on 2026-12-22 by the human, before the consumer migration. 50 (`database-diff-tools`) and 51 (the `deep-research` skill) are created by the migration's first session; until their files exist, this ticket is blocked.

## Question

Three more local repositories of the human's do not use `harvest_web.py`. For each: does it adopt webharvest, and does anything the migration changed apply to it too?

The three have no git remote, and this repository is public: describe them here as below, never by name, path or content. Their paths are in the maintainer agent's memory for this project (`other-local-repos`); without it, ask the human.

- **A**: a repository that builds small games.
- **B**: a second LLM wiki, with ingestion written as a manual procedure in its `AGENTS.md`.
- **C**: a repository that manages the human's agent skills, with a small wiki of tools.

### 1. Adopting webharvest

Facts (checked 2026-12-22 by searching each repository for `harvest_web`, `webharvest`, `trafilatura`, `markitdown`, `deep-research` and `wiki-ingest`, and reading its `AGENTS.md`):

- None has a copy of `harvest_web.py` or calls it, so deleting it breaks none of them.
- **A** harvests no pages. It consults B. Starting point: nothing to do.
- **B** has ingested one source, read through a web-reading subagent. Its procedure says to read the whole source and never to copy it, so a harvest would go to a temporary directory. It has a friction log, where step 6 of the `webharvest` skill would write. Its own ingestion skill is deferred until two or three manual ingestions. Starting point: one sentence in its procedure, or wait for that skill.
- **C** ingests tools by cloning and running them; web pages are secondary. Its ingestion skill is planned from `wiki-ingest`, so it would inherit whatever 50 leaves there. Starting point: nothing now, review when that skill is written.

### 2. Reviewing what the migration did

Go through the Answers of 50 and 51 and their commits, and sort every change into: applies to A, B or C; belongs in a convention they share; or stays where it is. Look at least at:

- How a skill points to `webharvest` instead of copying its manual, with one new `--out-dir` per call.
- How `harness-evolve` links [`webharvest-intake`](48-friction-intake-skill.md): should B's and C's maintenance sessions do it too?
- What was decided on the harness-bound parts of `wiki-ingest` and `deep-research` (`define_subagent`, `invoke_subagent`, `Model: "flash"`), which Claude Code does not have. C has this in its friction log.
- Where project skills live (`.agents/skills/` or `.claude/skills/`) and which harness reads each: the repositories differ, and nobody has verified it.
- C calls `database-diff-tools`' `scripts/fetch_repo_meta.py` by absolute path: did the migration keep it working, and does the planned src-layout refactor of those scripts need to know?
- Anything else the migration changed or learned that is not in this list.

Real ingestions in B would also be evidence for [Harvesting composite sources](18-composite-sources.md).

## Limits

The three repositories are read only until the human approves a change in each; their `AGENTS.md` rule how to propose and commit it. Do not read their `meta/inbox.md` unless the human asks.

Done when each repository has a decision (a change applied with approval, a revisit trigger in its own friction log, or nothing, with the reason), every change of the migration has been sorted, and the map's Decisions so far has a line for this ticket.

## Comments

**2026-12-22, from [51](51-migrate-deep-research.md)'s test.** "Where project skills live and which harness reads each" is answered in [research 52](../research/52-skill-loading.md), tested with Claude Code 2.1.356 and Antigravity's CLI 1.6.2:

- Claude Code reads `.claude/skills/` and not `.agents/skills/`; Antigravity the opposite. A committed link, `.claude/skills` → `../.agents/skills`, serves both. `database-diff-tools` has it since its last commit of this date.
- When a project skill and a global one share a name, the global one wins in Claude Code and the project's in Antigravity: check A, B and C for repeated names.
- Antigravity's CLI drops, with no warning, a project link whose target is outside the repository.
