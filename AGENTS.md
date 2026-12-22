# webharvest

A CLI that harvests URLs and documentation trees as faithful Markdown, with explicit diagnostics, for LLM-wiki research agents.

## Project context

webharvest replaces `scripts/harvest_web.py` in `~/development/try/llm-wiki/database-diff-tools` and the copy in the `~/.claude/skills/deep-research` skill. Its consumers are LLM agents, so its help (`webharvest --help` and `webharvest help <topic>`) and the shipped skill in `skills/webharvest/` are its manual. The work towards v2 is planned in `.scratch/harvester-v2/map.md`.

- MUST read `CONTEXT.md` before naming a domain concept.
- MUST read `.scratch/harvester-v2/map.md` before starting a ticket of that effort, and the ticket's `Blocked by` tickets.
- MUST NOT commit full third-party pages. Snapshots stay in the gitignored `corpus/snapshots/`; committed fixtures are minimal, hand-reduced HTML (`corpus/README.md`).
- MUST NOT add challenge or captcha evasion, nor call remote extraction services from the CLI.
- MUST NOT create a git remote, push, or publish upstream issues/PRs without explicit approval from the human for that item.

## Repository Structure

- `src/webharvest/`. The package: `cli.py` (the only module that reads configuration, prints, builds the network and process adapters, and maps exceptions to exit codes) and the other modules, each described by the first line of its docstring (`docs/contributors/architecture.md#module-map`).
- `tests/`. Flat `test_<module>.py` files, `fakes.py`, `helpers.py` and `fixtures/<pattern>/*.html`. See `docs/contributors/testing.md`.
- `corpus/`. Benchmark corpus: committed `manifest.yaml` and `capture.py`; gitignored `snapshots/`. See `corpus/README.md`.
- `bench/`. Benchmark runner that scores extractors against `corpus/`. Like `corpus/`, a dev tool outside the wheel. See `bench/README.md`.
- `skills/webharvest/`. The agent skill shipped with the CLI.
- `skills/webharvest-intake/`. The maintainer's skill that brings consumers' friction notes about webharvest into `.scratch/`.
- `scripts/`. Development commands.
- `docs/`: documentation for humans and agents.
  - `docs/contributors/`: how to work on this repository.
  - `docs/adr/`: decisions that are hard to reverse.
  - `docs/agents/`: how the agent skills use this repository.
- `.scratch/`. Work history: maps, tickets and research. Not documentation, and not formatted or linted (`.prettierignore`, `.markdownlint-cli2.jsonc`).

## Ownership

You are the owner and long-term maintainer of the internal design: `src/`, `tests/`, `scripts/`, `bench/`, `corpus/capture.py` and `docs/contributors/`. Consolidate duplication and fix structure that gets in the way instead of building around it.

Not yours to change without the human's approval:

- The output contract: what `--help` and `webharvest help <topic>` document (flags, environment variables, exit codes, output format).
- Decisions in a ticket's `## Answer`: propose reopening them; don't deviate.
- The source repos (`redmine-cli`, `sigd-controlplane`, `database-diff-tools`, the `deep-research` skill): read only.

List every change the task didn't ask for in the final report, one line each.

## Workflow

- Always use `uv`, not pip.
- Run Python commands through uv: `uv run pytest`.
- If needed, activate the virtualenv with `source .venv/bin/activate`.
- Commits follow Conventional Commits, with optional scopes from module names (`fetch`, `prepass`, `bench`, `corpus`, `skill`…). While webharvest is a prototype (`README.md`), an output-contract change is an ordinary commit: no `BREAKING CHANGE:` footer, no `!`, no version bump, and don't propose them.

```bash
# 1. Make changes

# 2. Write tests for the changes

# 3. Format the code
./scripts/format.sh --quiet

# 4. Lint and type check the code, and fix the errors if any
./scripts/lint.sh

# 5. Run tests. Read docs/contributors/testing.md for the tiers
./scripts/test.sh # default suite: unit, cli and integration, with the coverage gate
```

## Commands

All development commands MUST be run from the top-level directory.

- `./scripts/install.sh`: Install Python, the virtualenv, the node tools and the pre-commit hooks, and link each folder of `skills/` into `~/.agents/skills/`.
- `./scripts/format.sh`: Format new and modified files. Outputs the files being reformatted. Use `--quiet` to get a short message instead of the list of files.
- `./scripts/lint.sh`: Run the static checks on the new and modified files. `--all` for the whole repository.
- `./scripts/test.sh`: Run the default test suite with the coverage gate. `--network` runs only the live-internet tier.
- `./scripts/clean.sh`: Remove build artifacts. `--all` also removes caches, `node_modules` and `.venv`, never `corpus/snapshots/`.
- `uv run corpus/capture.py`: Capture the corpus snapshots (see `corpus/README.md`).
- `uv run python -m bench run`: Score every extractor config on the corpus and regenerate `bench/RESULTS.md`; `verify` re-runs and diffs (see `bench/README.md`).

## Architecture patterns and Code Guidelines

**Remember:** Prioritize clarity and maintainability over cleverness. This is your core directive.

- Python code guidelines: `@docs/contributors/python-code-guidelines.md`
- The package as it is (seam, per-page flow, ports, module map): read `docs/contributors/architecture.md` before adding a module, a port or a stage.
- Testing strategy: `@docs/contributors/testing.md`
- CLI interface rules: `@docs/contributors/cli.md`
- All code, comments, docstrings and documentation must be in English.

## Testing guardrails for humans and agents

- Every behavior change MUST include tests (new tests or updates to existing ones); for `bench/`, see `docs/contributors/testing.md`.
- Every test declares exactly one tier (`unit`, `cli`, `integration`, `network`).
- The default suite MUST keep coverage of `src/webharvest` at or above the threshold in `scripts/test.sh`. Only ever raise it.
- `network` tests are opt-in only; do not run them unless required by the task.
- Before considering work done, run the tests relevant to the touched code and ensure they pass.
- Before adding logic to an existing file, check if it belongs there.
- If a file already has more than one clear responsibility, create a new module instead.

## Working rules

- **Verify before documenting.** Don't accept claims at face value, whether they come from the user or from older documents; check them first. In the documentation, state how each fact was verified, or mark it **(unverified)**.
- **One topic, one owner.** Each fact lives in one file; everything else links to it.
  - Owners: `--help` and `webharvest help <topic>` for flags, environment variables, exit codes and output format; `skills/webharvest/SKILL.md` for when and how agents use it; `docs/contributors/` for how to work here, and `docs/contributors/architecture.md` for the package's current structure (`docs/adr/` keeps the decisions as dated); `corpus/README.md` for the corpus; `bench/README.md` for the benchmark; the config files (`pyproject.toml`, `package.json`, `scripts/`…) for versions and numeric parameters.
  - **Link, don't copy.** Don't repeat versions, thresholds or other parameters outside their owner: explain the idea and point to the file. Deliberate stamps (the skill's `webharvest-version`) and dated facts are not copies.
  - **Progressive disclosure.** `AGENTS.md` says _when_ to read each file; detailed rules live only in that file.
  - When a change alters a documented fact, update its owner in the same commit.
  - `.scratch/`, `docs/adr/` and commit messages are dated records: their values are snapshots. Don't update them.
- **Be proactive.** Suggest documentation, methodologies, skills and tools that would make the work easier.
- **Ask clarifying questions.** Ask questions that help the user make decisions based on their actual use cases, and that build a shared understanding between the user and the agent.

## Agent skills

### Issue tracker

Issues and specs are tracked as local markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The triage workflow uses the canonical labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

This repo uses a single-context layout (`CONTEXT.md` + `docs/adr/` at the repo root). See `docs/agents/domain.md`.
