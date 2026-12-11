# Scaffold the package

Type: task (AFK)
Status: open
Blocked by: 08
Label: wayfinder:task

## Question

Apply [Package scaffolding decisions](08-scaffolding-decisions.md) mechanically so later slices start from a green, empty package. Done when `scripts/install.sh`, `scripts/lint.sh --all` and `scripts/test.sh` pass on a fresh clone.

Scope:

- `pyproject.toml` (uv_build, `requires-python >=3.14`, version `0.1.0`, author = human, **no license field**, `[project.scripts] webharvest`, `[dependency-groups]` `dev` and `bench`, `[tool.uv] exclude-newer = "7 days"`), `uv.lock`, `.python-version` 3.14.2. Runtime deps only what the skeleton imports (httpx may wait for the fetch slice).
- `src/webharvest/` with **only** `__init__.py` (`__version__` via `importlib.metadata`), `cli.py` (argparse, `main(argv) -> int`, `--version`, `--log-level` + `WEBHARVEST_LOG_LEVEL`, help epilog stub for precedence), `exit_code.py` (`ExitCode` IntEnum with what is known; [Output contract](04-output-contract.md) completes it) and `config.py` (frozen `Settings`, flag > env > default). **No empty `fetch`/`prepass`/`extract`/… modules** — the module set waits for [Design the package seams](12-package-seams.md).
- Tooling copied from redmine-cli with versions resolved fresh: `scripts/{install,test,lint,format,clean}.sh` (+ `config/`, `shell-functions/`, `util/`), `ruff.toml`, `pytest.ini` (tiers `unit`/`cli`/`integration`/`network`), `.pre-commit-config.yaml` (prek), `.editorconfig`, `.markdownlint-cli2.jsonc`, `.shellcheckrc`, `.npmrc`, `package.json`, `package-lock.json`, `prettier.config.js`, `.gitignore` additions (`.cache/`, `node_modules/`, `.coverage`; keep `corpus/snapshots/`). `test.sh`: coverage gate 90 over `src/webharvest`, `--network` opt-in. `lint.sh`: blocking `ty check` over `src/` and `bench/`. `clean.sh --all` must not touch `corpus/snapshots/`. `install.sh`: symlink `~/.claude/skills/webharvest` → `skills/webharvest`.
- `tests/`: `conftest.py` with sigd-controlplane's exactly-one-tier hook, `fakes.py`, `helpers.py`, `fixtures/`, `test_cli.py` (`--version`, `--log-level`, help contract).
- `corpus/capture.py`: drop the PEP 723 header, its deps move to the `bench` group; make it pass ruff + ty.
- Docs: `AGENTS.md` (sigd-controlplane shape; move the tracker pointers from the README), README rewritten in redmine-cli's shape (sections may be stubs), `CONTEXT.md` stub, `docs/contributors/{python-code-guidelines,testing,cli}.md` adapted from sigd-controlplane in English, `docs/adr/` with a README. No `CLAUDE.md`.
- `skills/webharvest/SKILL.md` stub (frontmatter with `metadata.webharvest-version`, body "pending output contract").
- One Conventional Commit (`build: scaffold package …` or split by area). **Do not create a remote or push.**
