# Scaffold the package

Type: task (AFK)
Status: resolved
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

## Answer

Done on 2026-12-11 by applying [Package scaffolding decisions](08-scaffolding-decisions.md) mechanically, in five commits (`dd0765f`..`6a27e23`), plus a fix to `corpus/capture.py` (`59ff6c7`). Verified on a fresh clone: `scripts/install.sh`, `scripts/lint.sh --all` and `scripts/test.sh` pass (15 tests, 100 % coverage of `src/webharvest`). `scripts/clean.sh --all` left all 96 files of `corpus/snapshots/` byte-identical, including a dummy file placed there for the check.

- **Versions resolved fresh** under the 7-day cooldown: `uv add --bounds exact` (pytest 9.2.0, pytest-cov 7.1.0, ruff 0.17.6, ty 1.1.0, prek 0.6.0; bench: httpx 0.29.0, pyyaml 6.0.4), `npm install --before=<7 days ago>` (prettier 3.10.2, markdownlint-cli2 0.24.2, formatter-pretty 0.0.10), `prek update --cooldown-days 7` (ruff-pre-commit v0.17.6, the same as the locked ruff). `uv_build>=0.13.13,<0.14.0`, as `uv init` writes it with the local uv. `npm audit` reports 4 low-severity advisories in katex, a transitive dependency of markdownlint-cli2 (dev only).
- **`src/webharvest/`** holds only `__init__.py`, `cli.py`, `config.py` and `exit_code.py`, written test-first. `ExitCode` has `SUCCESS`, `BUSINESS_ERROR` and `ANOMALY`; `WARNING` waits for [Output contract](04-output-contract.md). `config.resolve_settings(log_level=…, environ=…)` receives the environment from `cli.py`; an invalid `WEBHARVEST_LOG_LEVEL` exits 2 with `webharvest: error: …`. `--version` prints `webharvest <version>`. With no arguments the CLI does nothing and exits 0, until the first subcommand.
- **Choices the decision list left open, taken here:**
  - `[tool.uv] default-groups = ["dev", "bench"]`, so `uv run` keeps the bench dependencies.
  - ty's scope is in `[tool.ty.src] include = ["src", "bench", "corpus"]`: decision 4 also puts `corpus/` under ty. `tests/` is not type-checked.
  - ruff 0.17 enforces `CPY001` (copyright notice); `CPY` is ignored in `ruff.toml` until [Choose the project license](10-project-license.md).
  - `authors` has the name only, no email; no `[project.urls]` and no `GIT_REPO` in `scripts/config/variables.ini` until the remote exists.
  - `network` tests are skipped by `tests/conftest.py` unless `RUN_NETWORK_TESTS=1`. `test.sh --network` runs only that tier, without coverage, and treats "no tests collected" as success.
  - `docs/agents/domain.md` copied from sigd-controlplane, for the "Domain docs" section of `AGENTS.md`.
- **Fixes to the copied scripts:** redmine-cli's `lint.sh` calls `stop_spinner` without defining it, so it failed when there were no changed files; the call is removed.
- **`corpus/capture.py`:** PEP 723 header dropped; `main()` split to meet the complexity limits; prints replaced by `sys.stdout`/`sys.stderr` writes (T201 stays allowed only in `cli.py`). Playwright stays a `uv run --with playwright` extra, not a bench dependency: its lazy import has a `ty: ignore[import-not-found]`.
- **Existing Markdown reformatted with prettier**, without content changes, so that markdownlint passes on the whole tree.
- **Not formatted or linted** (`.prettierignore`, `ignores` in `.markdownlint-cli2.jsonc`): the agent work history `.scratch/`, and the benchmark results that the bench regenerates and `bench verify` checks (`bench/RESULTS.md`, `bench/results/`). Prettier also skips `corpus/manifest.yaml`, which it would expand flow mapping by flow mapping (457 → 665 lines), and `tests/fixtures/**/*.html`, whose whitespace and markup are part of what they reproduce. redmine-cli's prettier hook passed `--ignore-path .ignore`, a missing file that made prettier bypass `.prettierignore` and `.gitignore`; the argument is dropped.

Found on the way and fixed (`59ff6c7`): `corpus/capture.py` read `case["incident_date"]`, but the manifest stores `incident: {date: …}`, so every Wayback lookup asked for the capture closest to now. All 39 cases were recaptured with `--force` on 2026-12-11: same HTTP outcomes as in [Build the benchmark corpus](03-build-corpus.md) (one DNS error, one 404, one 403 Cloudflare challenge, three AWS WAF 202; `diffypick-tcp-drop` still answers 200). 28 cases have a Wayback record; the other 11 are the two cases that already are Wayback URLs (skipped by design) and nine for which the availability API returned no capture. Because every incident is from the last three weeks, the closest capture to the incident is mostly the same as the closest to now (for example `20261119` for `redgate-sql-compare-product`).
