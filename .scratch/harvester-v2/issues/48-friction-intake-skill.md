# A skill to bring consumer friction into webharvest

Type: task (AFK)
Status: open
Blocked by: 46
Label: wayfinder:task

> Opened on 2026-12-21 by [Revisit triggers from consumer runs](46-consumer-revisit-triggers.md), decision 3.

## Question

Write the skill that a consumer's maintenance session (`database-diff-tools`' `harness-evolve`) links to turn the `webharvest:` entries of its friction log into concrete data or tickets in this repo's `.scratch/`.

Read first: `.scratch/harvester-v2/map.md` (its "Not yet specified": each revisit trigger and its owner); the Answer of [46](46-consumer-revisit-triggers.md); `skills/webharvest/SKILL.md` step 6 (what the consumer agent writes, and with which fields); `database-diff-tools/meta/friction-log.md` (read only: its format and its review rule); `docs/agents/issue-tracker.md`; `AGENTS.md`'s working rules.

Scope:

- Where it lives and how it reaches the consumer: under `skills/` next to `webharvest`, linked by `scripts/install.sh` the same way, or a section the `webharvest` skill points to. Decide with the reasons.
- What it does with each entry: reproduce it when it can (the command and URL recorded), match it to the trigger or fog patch it fires, or to a ticket; record it in this repo as a dated Comment on that ticket, a line in the map's fog patch, a corpus candidate, or a new ticket; then tell the human which consumer entries can be deleted from their log (the consumer's own session deletes them: this skill never writes into the consumer's repo).
- What it never does: publish anything (GitHub issues included), copy a third-party page into the repo (`AGENTS.md`), or decide a trigger's outcome without the human.
- A review with `/writing-great-skills` before closing.
- The consumer side (`harness-evolve` and `wiki-ingest` linking the skills) is the consumer migration's, in the map's fog.
