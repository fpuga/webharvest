# Research 51: how a skill asks for subagents in more than one harness

For [`issues/51-migrate-deep-research.md`](../issues/51-migrate-deep-research.md). Gathered on 2026-12-22: seven web searches; 33 pages harvested with webharvest `0.2.0a1` (two forum threads rendered and incomplete, read again through their `/raw/` URL); [obra/superpowers](https://github.com/obra/superpowers) cloned at `522986d` (2026-12-11). Local facts come from this machine.

## Local facts

- The current calls are Antigravity's: its local transcripts hold 84 `invoke_subagent` calls with `Model`, `Prompt`, `Role` and `TypeName`, and 23 `define_subagent` calls.
- Claude Code's subagent tool takes a type, a prompt and a model alias (`haiku`, `sonnet`, `opus`, `fable`). It has no parameter for a system prompt.

## Official documentation

- **Agent Skills specification**, <https://agentskills.io/specification.md>. Says nothing on subagents, models or tool names. `compatibility` (optional, up to 500 characters) states environment requirements, for example "Requires git, docker, jq, and access to the internet"; "Most skills do not need the `compatibility` field."
- **Agent Skills, client guide**, <https://agentskills.io/client-implementation/adding-skills-support.md>. Running a skill in a subagent is "an advanced pattern only supported by some clients".
- **Antigravity**, <https://antigravity.google/docs/subagents.md>. Two ways to have a custom subagent: a Markdown file in `.agents/agents/` or `~/.gemini/config/agents/`, or `define_subagent` for a session. `self`, built in, is a clone of the caller with the same tools. Model tiers: `inherit`, `flash`, `pro`. A misspelled name in `tools` can hang the subagent.
- **Claude Code, subagents**, <https://code.claude.com/docs/en/sub-agents.md>. Custom subagents are files in `.claude/agents/` or `~/.claude/agents/`. `general-purpose`, built in, has every tool available to subagents and by default the parent's model. The model given in the call wins over the definition's. A subagent does not see the conversation nor the skills already invoked.
- **Claude Code, skills**, <https://code.claude.com/docs/en/skills.md>. `context: fork`, `agent` and `model` are its own frontmatter fields; outside Claude Code only the specification's are valid, and claude.ai uploads reject the others. Project skills load from `.claude/skills/`; `.agents/skills/` is not listed; symlinked folders work.
- **OpenCode**, <https://opencode.ai/docs/agents/>. Its own agent files and `provider/model` names; `general`, built in, has broad tool access. A subagent without a model inherits the parent's.

So the three harnesses share: a built-in subagent with write access, a model chosen per call, and a prompt. They do not share: the definition file, its folder, the names of tools and models.

## Practice and articles

- **superpowers**, a skill collection kept for more than six harnesses. Its skills "speak in actions" ("dispatch a subagent"), and one short reference file per harness holds only what the action does not tell; for Antigravity: `invoke_subagent` with `self` for full-capability work, `research` for read-only. It had full tool tables and pruned them in 6.1.0 (2026-06-30): they "restated guidance modern agents already follow".
  - Models by tier, never by name: "fast, cheap", "standard", "most capable". "Always specify the model explicitly": an omitted one inherits the session's, often the most expensive.
  - "Turn count beats token price": the cheapest models "routinely take 2-3× the turns on multi-step work"; it sets a mid tier as the floor for work from prose descriptions. Its own experience, no data given.
  - "Hand artifacts over as files": pasted text stays in the coordinator's context, so the dispatch carries a path introduced as "read this first".
- **wshobson/agents, "Authoring portable plugin content"**, <https://raw.githubusercontent.com/wshobson/agents/HEAD/docs/authoring.md>. One source for seven harnesses. "Talk about actions, not tools": not "Spawn a subagent via the `Task` tool" but "Delegate to a subagent". A generator maps models: `haiku` to Antigravity's `flash`, `sonnet` and above to `pro`.
- **yage.ai, "Agent Skills Standardized the File Format, but Each Harness Still Plays by Its Own Rules"** (2026-07-20, declared 100% AI generated), <https://yage.ai/share/agent-skills-harness-portability-en-20260720.md>. Describe generic actions, keep a restrained core with thin adaptations, test in each harness in use. Claude Code is the only mainstream client it examined that does not scan a project's `.agents/skills/`; Claude Code's documentation agrees.

## Which model, and which effort

- **Antigravity takes a tier, not a model** (`inherit`, `flash`, `pro`), and what a tier means changes: since CLI 1.5.11 (November 2026) `flash` is Gemini 4 Hydrogen at High and `pro` the same model at XHigh, says a member of the forum who answers for the product, <https://discuss.ai.google.dev/raw/200144>; before that, both were Gemini 3.8 Flash. Installed here: 1.6.0, whose mapping was not checked. `/agents` shows the model each subagent got.
- **Antigravity has no effort per subagent**, <https://discuss.ai.google.dev/raw/189378> (October, CLI 1.4.2; its documentation still lists no such field). `inherit` takes the session's, as users report; a tier brings its own.
- **Claude Code** passes `model` and `effort` per call (`effort` since 2.1.292; installed here: 2.1.356), but `effort` only when the human or a skill asks for a level. Without `effort`, a subagent on the session's model runs at the session's level; on another model that level does not apply, <https://code.claude.com/docs/en/model-config.md>.
- **Anthropic, "Choosing a Claude model and effort level in Claude Code"** (Lydia Hallie, 2026-07-07), <https://claude.com/blog/claude-model-and-effort-level-in-claude-code>. Effort sets how many files the model reads, how much it verifies and how far it pushes. "If Claude got it wrong by skipping a file, not running the tests, or bailing on a refactor partway through, pick a higher effort level"; if it had the context, tried, and was still wrong, a more capable model. Claude Code's documentation gives `high` for "work where verification matters or edge cases are likely".
- **Anthropic, "How we built our multi-agent research system"** (2025), <https://www.anthropic.com/engineering/multi-agent-research-system>. Opus 4 leading Sonnet 4 subagents beat Opus 4 alone by 90.2% on its internal evaluation; it does not compare with Opus subagents, so it does not say what the cheaper model costs in quality. On BrowseComp, token usage alone explained 80% of the variance.
- **The human's experience**: at low effort, models got lazy following references and detecting and correcting ingestion problems. It is the case the first Anthropic article assigns to effort.

No source compares the same ingestion with an inherited and a cheaper model.

## What follows

1. The sources that address it agree on **actions, not tool names**. None recommends repeating exact calls per harness inside each skill; the tables that existed were pruned.
2. Model and effort are the exception: they cannot be deduced. The names go stale within months, and effort matters more than the model for this work.
3. **Inference, not a source's recommendation**: registering a subagent is unnecessary here. With the system prompt in a file of the skill, any built-in write-enabled subagent can be told "read this file first and follow it". The same prompt then serves every harness, the coordinator does not paste it once per subagent, and `wiki-backfill` can point to `wiki-ingest`'s. Its cost: the text arrives as something read, not as a system prompt, and the subagent could skip the read. `wiki-ingest` already hands over its playbooks and the `webharvest` skill this way.
4. A definition file per harness gives a true system prompt, but as two files with different model names, plus an installation step.
5. For [52](../issues/52-other-local-repos.md): Claude Code does not discover the skills of a project that keeps them only in `.agents/skills/`, by its documentation; not tested. A symlink from `.claude/skills/` is the documented way.
