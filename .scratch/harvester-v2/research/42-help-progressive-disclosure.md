# Research 42: progressive disclosure for a CLI's manual read by agents

For [`issues/42-help-progressive-disclosure.md`](../issues/42-help-progressive-disclosure.md). Gathered on 2026-12-18: three web searches, eleven pages read through a fetch agent (an article's own quotes are marked as quotes; the rest is paraphrase), and four local CLIs run (`gh` 2.x, `git`, `uv`, `webharvest` 0.1.0 at `79c0df0`).

## webharvest today (measured)

- `webharvest --help`: 120 lines / 904 words. `webharvest page --help`: 124 lines / 930 words. Both print the whole manual (configuration, output, stdout/stderr, diagnostics, exit codes); they differ only in the usage line, the positional arguments and the options block. With `crawl` coming, a third copy would follow.
- `skills/webharvest/SKILL.md`: 118 lines.

## Sources, and what each says

**Agent skills (the layering model).**

- Anthropic Engineering, "Equipping agents for the real world with Agent Skills" (Zhang, Lazuka, Murag, 2025-10-16), <https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills>. Three levels: name and description (always loaded), `SKILL.md` body (loaded when relevant), bundled files (read only when the body points to them). Split when a file becomes "unwieldy"; keep rarely combined paths apart. No measurements.
- Google skill-reach, "Progressive Disclosure" (no author or date), <https://google.github.io/skill-reach/concepts/progressive-disclosure/>. The same three stages, with sizes: about 100 tokens per description, 1,000–10,000 tokens per body, assets on reference. Claude Code truncates descriptions at 250 characters and drops them past the catalogue budget. Configuration figures, not experiments.
- He, Zhao, Wang, Chen, "Is Progressive Disclosure All You Need for Long-Context Agents?", arXiv 2607.17598 (2026-07-20), <https://arxiv.org/abs/2607.17598>. Abstract only read. Controlled study: one level of disclosure helps as the material grows, a **second routing level "never helps and sometimes breaks accuracy outright, so one level is enough"**; "Progressive disclosure buys context, not intelligence." Its material is long books, not CLI manuals: the transfer to `--help` is my inference.

**CLIs for agents (practitioner posts, no measurements unless stated).**

- Ugo Enyioha, "Writing CLI Tools That AI Agents Actually Want to Use" (dev.to, 2026-02), <https://dev.to/uenyioha/writing-cli-tools-that-ai-agents-actually-want-to-use-39no>. Agents run `--help` first; top-level help lists the subcommands, each subcommand's help gives full detail; realistic examples; documented exit codes; errors with a suggestion.
- Archit Singh, "Designing CLI Tools for AI Agents" (2026-05-06), <https://archit15singh.github.io/posts/2026-02-28-designing-cli-tools-for-ai-agents>. "Agents read --help before they read documentation." Examples in each subcommand's epilog; the agent-side snippet "doesn't document commands – --help does that. It documents behavior." Errors as "road signs" naming the next command.
- ACLI spec, "Progressive Discovery" (no author or date), <https://alpibrusl.github.io/acli/spec/discovery/>. The most prescriptive: learn the tool "incrementally, starting from `--help`"; fixed help sections (description, usage, arguments, options, examples, see also); a JSON `introspect` command tree for machines.
- Keyboards Down, "Agent-first CLIs are about reducing turns, not JSON" (dev.to, 2026), <https://dev.to/keyboards_down/agent-first-clis-are-about-reducing-turns-not-json-3ahi>. The counterweight: every nested `--help` call costs a turn; prefer one capabilities index over walking the tree.
- Julien Vallini (Alpic), "Designing a CLI for Both Humans and Agents" (dev.to, 2026), <https://dev.to/alpic/designing-a-cli-for-both-humans-and-agents-4069>. Agents try `--help` "as a first reflex", but loading a skill that documents the CLI beforehand is the more reliable way into context.
- Sriram Madapusi Vasudevan, "Keep the Terminal Relevant" (InfoQ, 2025-08-08), <https://www.infoq.com/articles/ai-agent-cli>. Environment variables in an "Environment" section of `--help`; exit codes documented and stable.
- Stefan Judis, "MCP vs CLI: Are CLIs Really More Token-Efficient?" (Checkly, 2026-07-30), <https://www.checklyhq.com/blog/mcp-vs-cli-token-efficiency/>. One task, three runs: CLI + skill 45k–48k context tokens vs MCP 48k–50k, "no big difference"; current harnesses defer tool schemas. Does not measure `--help` itself.

**General CLI guidance.**

- Command Line Interface Guidelines (Prasad, Firshman, Tashian, Parish; undated), <https://clig.dev/>. Concise help by default, extensive help on `--help`; lead with examples, put many of them elsewhere; most common flags first; `help` and `help <subcommand>` for git-like tools; terminal docs that ship with the installed version (`npm help ls`).

## Local precedents (run on 2026-12-18)

- `gh help` lists **help topics** beside the commands: `environment`, `exit-codes`, `formatting`, `reference` (the whole manual, 2,291 lines / 12,508 words), and others. `gh help environment` prints only the variables.
- `git help -g` lists concept guides (`glossary`, `workflows`…), reached as `git help <concept>`.
- `uv --help` is "the concise help"; `uv help <command>` gives the long form.

## What the sources agree on, and where they split

- Agree: agents start from `--help`; each subcommand has its own help; examples help; exit codes are documented; only one level is loaded eagerly, the rest on reference with a cue saying when.
- Split: walking help costs turns (Keyboards Down) vs loading less context (skills); `--help` vs a preloaded skill as the reliable entry point (Alpic).
- Not found: any measurement of how agents use help topics, or of where a CLI manual's size starts to hurt.
