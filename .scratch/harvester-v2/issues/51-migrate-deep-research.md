# Migrate the deep-research skill to webharvest

Type: task (HITL)
Status: resolved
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

## Answer

Done on 2026-12-22, each repository's changes approved by the human. Commits: `38c0918` in the global skills' repository and `50d2199` in `database-diff-tools` (branch `improve-harvest`: `uv run pytest` 16 passed, `build_wiki.py --check` clean). No copy of `harvest_web.py` is left in either.

### Decided by the human

1. **A skill states the action, not the tool**: "use subagents that can write files, run shell commands and use the network". No `define_subagent`, `invoke_subagent` or table per harness. From [research 51](../research/51-portable-subagents.md), asked for by the human.
2. **The subagent's prompt is a file it reads first** (`references/researcher.md`), not a registered system prompt. The human accepted the risk that a subagent skips it; the report's fixed sections reveal it.
3. **Nothing on model or effort**: subagents run on the session's, the default of both harnesses. Whether to ask for something else is [54](../../after-prototype/issues/54-subagent-model-and-effort.md), after the prototype.
4. **No check that webharvest is installed**, which reverts 50's change 6: it helps once and is read on every run, and the `webharvest` skill already says what to do. The prerequisite is declared instead: `README.md` in `database-diff-tools`, the `compatibility` field in `deep-research`.

### Changes

- **`deep-research`**: `scripts/harvest_web.py` deleted; `SKILL.md` keeps the coordinator's part (delegate, check what returns); `references/researcher.md` holds the subagent's steps, with the `webharvest` skill in place of the `trafilatura`, `scrape`, `html2text`, `pandoc` and `wget` recipes. `docling` and `markitdown` stay for PDFs and office files. The description lists triggers only.
- **`wiki-ingest`**: the shared prompt moved to `references/researcher.md`; sections renumbered; both playbooks point to the file.
- **`wiki-backfill`**: dispatches and handles reports as `wiki-ingest` says, with the same file, and copies `webharvest:` notes whole. This closes what 50's review left open there.
- **All three**: reports end with `SOURCES`, `QUESTIONS_FOR_HUMAN` and `FRICTION_NOTES`, "none" when empty. What a skill tells the agent to ask the human comes back as a question, and the coordinator asks them all at once: 50's other open point.
- `database-diff-tools`' `AGENTS.md` no longer names `flash`.
- **Here**: `bench/` and `corpus/README.md` speak of `harvest_web.py` in the past.

The drafts were reviewed with `/writing-great-skills`: appeals to effort ("ZERO LAZINESS") gave way to completion criteria a coordinator can check, the reason for `SOURCES`.

### Learned, for [52](52-other-local-repos.md)

- What the harnesses share is a built-in write-enabled subagent and a prompt; definition files, tool names and model names differ, and the names change within months.
- By its documentation, Claude Code does not discover skills kept only in a project's `.agents/skills/`, as `database-diff-tools`' are; a symlink from `.claude/skills/` is the documented way. Not tested.
- A prerequisite belongs in a README or `compatibility`, not in a step.
- [55](55-render-worse-than-static.md): on Discourse, `--render auto` loses posts that the static page has.

**Not verified**: no subagent has run with the new prompts, in Claude Code or in Antigravity.

## Comments

**2026-12-22, after the Answer: the prompts tested in Claude Code.** One `deep-research` run with one subagent, three sources and no mention of a test, on the session's model and effort: [research 52](../research/52-skill-loading.md). Checked in its log: it read `researcher.md` first, then the `webharvest` skill; it read the three sources and added related pages; its report had the three sections, and `SOURCES` told apart the pages it harvested and did not open. 352 s, 43 tool calls, about 202,000 tokens. Still not verified: `wiki-ingest` and `wiki-backfill` with their new prompt, and any of the three in Antigravity.

- The subagent ran Antigravity's CLI to test its claims, and one run made a model call on the human's account, found in the system keyring. The human decided against a rule that forbids it.
- `database-diff-tools` now links `.claude/skills` to `.agents/skills/`: Claude Code loaded none of its skills before, and loads the four now.
- Friction note, reproduced: `https://antigravity.google/docs/skills` (`webharvest 0.2.0a1`, `harvested`, 200) comes with the breadcrumb and menus glued into words, a "Section titled" link after the headings and a closing survey. `--render never` gives the same 2,432 words, so the noise is in the static page and not added by a render; `auto` rendered it for `<div role="status">` and gained nothing. The site's `.md` twin is clean, and the skill already says to try it first. Boilerplate noise is accepted by [06](06-extraction-strategy.md).

**2026-12-22, the same test in Antigravity**, run by the human from `database-diff-tools` with the same question and sources, on Gemini Neon. Checked in its local transcripts:

- The coordinator dispatched `self` with `Model: "inherit"`, its own choice of words for "nothing said", and the human saw the session's model in `/agents`. Its prompt began with the line the skill gives.
- The subagent read `researcher.md` and the `webharvest` skill in its first turn, harvested 33 pages in seven calls, each with a new `--out-dir`, all `harvested` with no diagnostic, and used `curl` for JSON and the documentation's search. It left the repository clean and returned the three sections, in 5 min 40 s.
- It agrees with Claude Code's run on every main answer. It worked from the documentation only, where the other also ran both CLIs; so it repeats what Antigravity's documentation says of the CLI-only folders (they win over everything), which the other run saw contradicted in 1.6.2, and calls links to skill folders undocumented, where the other saw that a link leaving the repository is dropped. Its document is about twice as long.
- Its `SOURCES` says "used" of pages it only searched (both changelogs, among others), which the other run told apart. Left as it is: one case.

For [54](../../after-prototype/issues/54-subagent-model-and-effort.md): neither run was lazy on the session's model. Neither says how a cheaper model does.
