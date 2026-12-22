# Research 52: how Claude Code and Antigravity load a project's skills

For [`issues/52-other-local-repos.md`](../issues/52-other-local-repos.md). Written by a `deep-research` subagent, as the test of [51](../issues/51-migrate-deep-research.md)'s new prompts. The coordinator checked again only that Claude Code loads no skill of `database-diff-tools` without the link, and its four with it.

Checked on 2026-12-22 against the live docs, `obra/superpowers` at commit `522986d` (plugin version 7.1.0), Claude Code 2.1.356 and Antigravity CLI (`agy`) 1.6.2.

Each fact is marked by how it is known:

- **[doc]**: stated by the linked page.
- **[lab]**: observed by running the two CLIs on throwaway repositories with an empty configuration directory (see [Lab method](#lab-method)).
- **(unverified)**: neither.

The Antigravity App was not run: everything about it is [doc].

## Answer

A repository that keeps its skills only in `.agents/skills/` already works in Antigravity. Claude Code does not read that folder. One committed relative symlink fixes it:

```bash
mkdir -p .claude
ln -s ../.agents/skills .claude/skills
git add .claude/skills
```

- Claude Code loads the skills through the link, also in a fresh `git clone`. Without the link it loads none of them. [lab]
- `agy` lists each skill once with the link in place: it does not read `.claude/skills/`. [lab]
- The docs promise less than the lab shows: they say that a `<skill-name>` **entry** may be a symlink, and do not mention linking the whole `skills` folder ([Claude Code skills](https://code.claude.com/docs/en/skills)). Whole-folder links do have a changelog fix, "Fixed Linux sandbox failing to start when `.claude/skills` or `.claude/hooks` is a symlink" (2.1.178, [changelog](https://code.claude.com/docs/en/changelog)). To stay on the documented form, link each skill: `ln -s ../../.agents/skills/<name> .claude/skills/<name>`. That works too [lab], but every new skill needs its own link.

## Where each one looks

| Scope | Claude Code | Antigravity App | Antigravity CLI |
| --- | --- | --- | --- |
| Project | `.claude/skills/<name>/SKILL.md` | `.agents/skills/<name>/SKILL.md` | the same as the App |
| Global | `~/.claude/skills/` | `~/.gemini/config/skills/`, `~/.agents/skills/` | those two, plus `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` |
| Organization | `.claude/skills/` in the managed settings directory | not covered by the pages read | not covered by the pages read |
| Plugins | `<plugin>/skills/`, named `plugin:skill` | `<plugin>/skills/`, named `plugin:skill` | the same, from `~/.gemini/config/plugins/` or `.agents/plugins/` |
| Other folders | `--add-dir DIR` loads `DIR/.claude/skills/` | `skills.json` manifests | `skills.json` manifests; `--add-dir DIR` loads `DIR/.agents/skills/` |

Sources: [Claude Code skills](https://code.claude.com/docs/en/skills), [Antigravity skills](https://antigravity.google/docs/skills), [Customization discovery](https://antigravity.google/docs/customization-discovery), [Antigravity plugins](https://antigravity.google/docs/plugins). All [doc].

Details that matter:

- **Claude Code and `.agents/`**: the skills page names no `.agents/` path, and a repository with only `.agents/skills/` loaded nothing [lab]. Claude Code does read `AGENTS.md`, but not "anything under a `.agents/` directory" ([memory](https://code.claude.com/docs/en/memory)) [doc].
- **Antigravity and `.claude/`**: `agy` did not load a skill kept only in `.claude/skills/` [lab]. The migration guide says to move workspace skills to `.agents/skills/` ([Migrate from Claude Code](https://antigravity.google/docs/migration/claude-code)) [doc].
- **Legacy names**: Antigravity still recognizes `.agent/`, `_agents/` and `_agent/` ([Customization discovery](https://antigravity.google/docs/customization-discovery)) [doc].
- **`~/.agents/skills/`** is recent: the CLI reads it since 1.5.16 and the App since 2.36.0 ([Antigravity changelog](https://antigravity.google/docs/changelog)) [doc].

### Search order in the tree

- **Both** read the project folder where the session starts and each parent up to the repository root [doc].
- **Below the start folder**: Claude Code loads a nested `.claude/skills/` once it works on files there; Antigravity never searches subfolders [doc].
- **Depth**: Antigravity scans one level, `skills/<name>/SKILL.md`, plus versioned packages, `skills/<package>/<semver>/SKILL.md`. A deeper skill needs a manifest [doc]; `skills/cat/<name>/` was ignored [lab].
- **Git worktrees**: when a worktree has no `.claude/skills` at its root, Claude Code loads the main checkout's; with one, only that copy ([worktrees](https://code.claude.com/docs/en/worktrees)) [doc]. A committed link is therefore present in each worktree.

## Which skill wins when a name is repeated

The two harnesses decide personal against project the opposite way.

| Conflict | Claude Code | Antigravity |
| --- | --- | --- |
| Personal and project | **Personal** wins (enterprise beats both) [doc] [lab] | **Project** wins over `~/.gemini/config/skills/`, which beats `~/.agents/skills/` [doc] [lab] |
| Built-in and yours | Yours, except for reserved names [doc] | Yours: built-ins come last [doc] |
| Plugin and yours | No conflict: `plugin:skill` [doc] | No conflict: `plugin:skill` [doc] |
| Repository root and subfolder, started in the subfolder | The subfolder's [lab]; not stated in the docs | The root's in `agy` [lab]; not stated in the docs |
| Repository root and subfolder, started at the root | Both load; the nested one also as `/<dir>:<name>` [doc] | Only the root's is found [doc] [lab] |

**Rule**: do not give a project skill the name of a global one. The same machine would run the global copy in Claude Code and the project copy in Antigravity.

**The docs and the CLI disagree on the CLI-only folders.** [Customization discovery](https://antigravity.google/docs/customization-discovery) and [the Gemini CLI migration page](https://antigravity.google/docs/cli/gcli-migration) say that `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/` take priority over everything. In `agy` 1.6.2 they came last among the folders tested: project, then `~/.gemini/config/skills/`, then `~/.gemini/antigravity-cli/skills/`. [lab] Do not rely on either order.

## Symlinks

| Link | Claude Code | Antigravity CLI |
| --- | --- | --- |
| Project, one skill, target inside the repository | loads [doc] [lab] | loads [lab] |
| Project, the whole `skills` folder, target inside the repository | loads [lab] | loads [lab] |
| Project, target **outside** the repository | loads [doc] [lab] | **does not load, and the log and listing give no warning** [lab] |
| Global, one skill or the whole folder, any target | loads [doc for one skill] [lab] | loads [lab] |
| The same target reached twice | loaded once [doc] | (unverified) |

- The Antigravity pages read do not say how links under `skills/` are treated. The nearest statement is in the [changelog](https://antigravity.google/docs/changelog), CLI 1.5.2: entries of a workspace's `.agents/skills.json` that point outside the workspace or its repository root "through absolute paths, `../`, or symbolic links are skipped". The lab result matches that rule. How the App treats links is (unverified).
- **Claude Code plugins** follow other rules: a link that leaves the plugin is copied if it stays inside the marketplace and skipped if it does not ([host a marketplace](https://code.claude.com/docs/en/plugins/host-marketplace)) [doc].
- **Antigravity plugins** with links that point outside the plugin are refused at install ([changelog](https://antigravity.google/docs/changelog)) [doc].

## Rules for a repository with `.agents/skills/`

1. Keep the real files in `.agents/skills/<name>/SKILL.md`, one level deep, each with a `description`, which Antigravity requires ([skills](https://antigravity.google/docs/skills)). Give `name` the folder's name: Claude Code takes the command from either one ([skills](https://code.claude.com/docs/en/skills)).
2. Commit `.claude/skills` as a relative link to `../.agents/skills`.
3. Link `.claude/skills`, never `.claude` itself: Claude Code refuses to create a worktree when `.claude` is a symlink ([worktrees](https://code.claude.com/docs/en/worktrees)).
4. Keep link targets inside the repository. A project skill linked from another checkout loads in Claude Code and is missing in `agy`; put it in a global folder instead.
5. Check both after a change: `/skills` in each harness. `agy -p /skills` prints the list without a session.

**Windows**: creating a symlink needs Administrator privileges or Developer Mode, and Git checks a committed link out as a plain text file unless `core.symlinks` is on ([memory](https://code.claude.com/docs/en/memory), said there of `CLAUDE.md`). With Windows contributors, avoid the link by turning the layout around: real files in `.claude/skills/`, and this `.agents/skills.json`, which `agy` loaded [lab]:

```json
{ "entries": [{ "path": ".claude/skills" }] }
```

**Hosted sessions**: Antigravity's remote agents load the repository's `.agents/skills` ([remote agents](https://antigravity.google/docs/remote-agents)); Claude Code cloud sessions load the repository's `.claude/skills/` and not `~/.claude/skills/` ([skills](https://code.claude.com/docs/en/skills)). Whether a cloud session follows the committed link is (unverified).

## How `obra/superpowers` does it

It does not use the project folders. It is **one plugin repository with one `skills/` folder at the root and one manifest per harness**. There are no symlinks in it, and its `.agents/` folder holds only a plugin marketplace file.

| | Claude Code | Antigravity |
| --- | --- | --- |
| Manifest | `.claude-plugin/plugin.json` | `.antigravity-plugin/plugin.json` |
| Install (`README.md`) | `/plugin install superpowers@claude-plugins-official` | `agy plugin install https://github.com/obra/superpowers` |
| How skills are found | default `skills/` folder; the manifest lists none | the same |
| Getting the first skill read | `hooks/hooks.json`: a `SessionStart` hook injects `using-superpowers` | no hook: the skill's description, "Use when starting any conversation", makes the model load it |

- Both load all 15 skills as `superpowers:<skill>`: Claude Code with `--plugin-dir`, `agy` after `agy plugin install <clone>`. [lab]
- It chose the description over a hook because `agy` 1.3.1 had no session-start event. `agy` 1.5.16 added one, and the project kept its choice (`docs/porting-to-a-new-harness.md`).
- Antigravity supports this layout on purpose: `.antigravity-plugin/plugin.json` is for "multi-provider repositories that also ship `.claude-plugin/plugin.json`" ([build plugins](https://antigravity.google/docs/build-plugins)).
- Its porting guide forbids installing by copying skill files or editing the user's global configuration (`docs/porting-to-a-new-harness.md`).

**When to copy it**: to distribute skills to other people's projects. For skills that only serve the repository they live in, the link is enough.

## Avoid

- Expecting Claude Code to read `.agents/skills/` because it reads `AGENTS.md`.
- Two real copies of a skill in `.claude/skills/` and `.agents/skills/`: nothing keeps them equal.
- Project links to folders outside the repository.
- Grouping folders (`.agents/skills/<group>/<name>/`): Antigravity skips them.

## Lab method

Each case was a `git init` repository with tiny skills whose description names their folder.

```bash
# Claude Code: the first event lists the loaded skills. No sign-in is needed.
CLAUDE_CONFIG_DIR=$EMPTY claude -p hi --output-format stream-json --verbose </dev/null \
  | jq -c 'select(.subtype=="init") | .skills'

# Antigravity CLI: prints the skills and their descriptions.
HOME=$EMPTY agy --no-server -p /skills </dev/null
```

- For Claude Code, the winner of a repeated name was read from the session transcript after `claude -p /<name>`.
- An empty `HOME` does not sign `agy` out: it still finds the account in the system keyring. `-p /skills` is answered by the CLI, but `-p /<name>` runs a model turn.
