# A skill to bring consumer friction into webharvest

Type: task (AFK)
Status: resolved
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

## Answer

Resolved on 2026-12-22 (AFK). The skill is [`skills/webharvest-intake/`](../../../skills/webharvest-intake/SKILL.md), commit `0008d19`. No decision of the human's came up: the output contract, earlier Answers and the consumer's repo are untouched.

### Where it lives and how it reaches the consumer

A skill of its own under `skills/`, linked into `~/.agents/skills/` (the human's choice over `~/.claude/skills/`, 2026-12-22) by `scripts/install.sh`, which now links every folder of `skills/`. Reasons:

- **Not a section of the `webharvest` skill.** That skill is loaded by content sessions, and its step 6 tells them never to write into webharvest's repository; the intake does exactly that, in another kind of session. Each would load text meant for the other.
- **Not a project skill of this repo.** The session that needs it starts in the consumer (`harness-evolve`), where this repo's project skills are not loaded.
- **A symlink suits it better than any other channel**: the skill needs a clone to write into, and `readlink -f` on its own link gives the clone's path, so no path is configured. A copy without a clone would be of no use, so the install channel for consumers ([after-prototype](../../after-prototype/map.md)) does not affect it.
- **Model-invoked** (it has a description): `/writing-great-skills` says another skill cannot reach a user-invoked one, and `harness-evolve` must.

### What it does with each entry

Five steps, each with a completion criterion: **collect** the `webharvest:` entries (deferred ones too, or notes the human passes on from a final report), leaving out those an earlier intake recorded; **reproduce** each once on the clone's code (verdict: reproduced, fixed, not reproduced, not run); **match** it to an open ticket, a fog patch, a trigger in a resolved ticket, or none, comparing it with the trigger's own words (fires, counts, does not fire), and note a corpus candidate; **record** it as a dated Comment, a sentence in the fog patch or a new ticket; **report** what to delete from the consumer's log, what stays, and each fired trigger for the human to decide, one at a time.

- Steps 1 to 3 write nothing, so they fit `harness-evolve`'s read-only Phase 1; the records wait for its approval gate.
- An entry can be deleted once its record is committed here, or when the human drops it. Its title is kept verbatim in the record, which is how the next intake finds it.
- `webharvest --version` does not tell which code the note ran, since a prototype takes no version bumps: the skill uses the note's date and `git log`.

### What it never does

It does not write into the consumer's repo, push, open GitHub issues, copy pages, or decide a trigger's outcome. One risk the ticket did not name: this repo is **public** (`gh repo view`, 2026-12-22), so a record in `.scratch/` is published by the next push. The skill keeps private pages, addresses, repositories and tasks out of the records.

### Verification

- **Dry run** (2026-12-22) by this session, in a throwaway clone with an invented log of three `webharvest:` entries and one of the consumer's own. Collection took the three. GitHub's `/settings/profile` was reproduced live (harvested, no diagnostic, `final_url` the login page), matched to the fog's "Login and paywall pages" as not firing (a URL picked on purpose), recorded there, and found again by its title. xSQL's frame page (`no_content`) and a reused `DIR` came out as covered by the skill and the help.
- **It found three faults in the draft, fixed**: titles and URLs from a note went in double quotes, where a backtick in a title would run as a command (now single quotes); the trigger search used a pattern that `ugrep`, this machine's `grep` in Claude Code, rejects; and the table had no row for an entry already fixed or out of scope.
- **`install.sh`**: only its link block was run, with a temporary `HOME`: both links are created, and a real folder of the same name is kept with a warning.
- **`/writing-great-skills` review**: "intake" and "evidence" as leading words; a two-branch description; a checkable criterion per step; fields left to step 6 of the `webharvest` skill and ticket formats to `docs/agents/issue-tracker.md`, not copied.
- `./scripts/lint.sh` clean; `./scripts/test.sh` 1387 passed, coverage 100 %.

**Not verified**: an intake on a real note (the consumer's log has no `webharvest:` entry yet), or by an agent that did not write the skill. The first real one is the test.

### Left for the human or the migration

- Done on this machine on 2026-12-22, at the human's request: the skill's link, and the CLI on `PATH` with `uv tool install --editable .` (`README.md`, "Development"). `./scripts/install.sh` creates the link but also recreates the virtualenv; the link alone: `ln -sfn "$PWD/skills/webharvest-intake" ~/.agents/skills/webharvest-intake`. Claude Code reads `~/.claude/skills/` (its docs, 2026-12-22), which on this machine points to `~/.agents/skills/`; elsewhere it needs a link of its own.
- `harness-evolve` naming the skill is the consumer migration's (the map's fog).

### Changes the ticket did not ask for

- `scripts/install.sh` links every folder of `skills/` instead of one by name.
- `README.md` and `AGENTS.md` name the new skill, and `AGENTS.md`'s line on `install.sh` follows the change.
- Asked for by the human on 2026-12-22, after the resolution, and folded into the same commits: `README.md` says how to install the `webharvest` skill without a clone, warns that it writes to the friction log, and invites users to open GitHub issues (agents still never do: 46; Comment on [49](../../after-prototype/issues/49-feedback-beyond-the-author.md)); the fog patch "Install channel for consumers" moved to after-prototype.
