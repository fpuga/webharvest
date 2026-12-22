# Migrate the deep-research skill to webharvest

Type: task (HITL)
Status: open
Blocked by: 50
Label: wayfinder:task

> Opened on 2026-12-22 by the human, from the map's fog "Consumer migration", by the session that works on [50](50-migrate-database-diff-tools.md).

## Question

Replace the global `deep-research` skill's copy of `harvest_web.py` with the `webharvest` CLI and skill, and decide how the skill spawns its subagents in more than one harness.

Read first: `.scratch/harvester-v2/map.md`; the Answer of [50](50-migrate-database-diff-tools.md), which did the same for `wiki-ingest`; `skills/webharvest/SKILL.md`; `~/.claude/skills/deep-research/SKILL.md`.

Scope:

- Delete the skill's `scripts/harvest_web.py` and rewrite its harvesting sections (3.A, the workflow's web step and 4) to link the `webharvest` skill, not copy its manual, with a new `--out-dir` per call.
- **Decide the harness-bound parts.** The skill calls `define_subagent` and `invoke_subagent` and always asks for `Model: "flash"`. Claude Code has none of the three (its subagent tool takes an agent type and its own model names), so there the skill cannot be followed as written. 50 left the same parts in the consumer's `wiki-ingest` untouched and wrote its changes so that they hold for any harness. Options, none chosen: state the need in neutral terms (a write-enabled subagent, with network and a shell, on a fast model) and let each harness map it; a table with one row per harness; one harness only, said so in the description. The choice should serve `wiki-ingest` too.
- Once the last copy is gone, put the present-tense mentions of `harvest_web.py` in the past: `bench/configs.py` ("Today's behaviour"), `bench/README.md` ("uses") and the like in `bench/` and `corpus/README.md`. The baseline keeps its name, and its flags are already in `bench/`.

## Limits

- The `deep-research` skill is read only (`AGENTS.md`) until the human approves its changes in this ticket.
- What webharvest gets wrong is recorded in `.scratch/`; its code does not change here.
- This repository is public: no private data and no name of the human's other local repositories.

Done when the skill has no copy of `harvest_web.py` or live reference to it, the harness question has the human's decision, and the Answer lists every change and everything learned, for [52](52-other-local-repos.md).
