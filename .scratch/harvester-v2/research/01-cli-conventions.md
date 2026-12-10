# Research 01: CLI conventions for `webharvest`

Resolves [`issues/01-cli-conventions.md`](../issues/01-cli-conventions.md).

**Sources inspected (read-only, 2026-12-10)**, abbreviated in citations:

- **RC**: `/home/fpuga/development/readi/redmine-cli` (5 commits, all 2026-10-09). Stdlib-only, argparse, agent-facing CLI.
- **SC**: `/home/fpuga/development/try/sigd-controlplane` (399 commits, 2026-03-26 → 2026-11-28). Typer, pydantic, uv workspace, large multi-domain CLI with a QGIS plugin.
- **TPL**: `/home/fpuga/development/readi/readi-python-cli-template`, the Copier template SC was generated from (`SC/.copier-answers.yml:2-3`). I consulted it only where neither repo covers a topic. **Caveat:** apart from `README.md`, its files are not committed (`git status` shows them all untracked; the only commit is "Initial commit"), so treat it as work in progress.

**How the facts were verified:** every claim comes from reading files or `git log` in those repos (`code` / `docs`). Nothing was installed or run there. Claims I could not check locally are marked **(unverified)**.

**Lineage:** RC's first real commit says "Stdlib only at runtime; tooling adapted from sigd-controlplane" (`RC` commit `a149762`). The shared tooling (scripts, ruff base config, pre-commit, prettier, markdownlint, editorconfig) comes from TPL through SC. RC is therefore the **newest and leanest** take on the user's conventions, and SC is the **most elaborate** one.

---

## Summary: conventions to adopt

1. **src layout, built with `uv_build`, managed with uv.** Commit `uv.lock`. Pin the development interpreter in `.python-version` (3.14.2). Set `[tool.uv] exclude-newer = "7 days"` as a supply-chain cooldown. Expose the console script through `[project.scripts]`, and install it with `uv tool install git+…` (`RC/pyproject.toml:26-35`, `RC/README.md:7-9`, `SC/README.md:13`).
2. **A thin CLI over pure logic.** The CLI layer only parses arguments, wires adapters together (the composition root), maps exceptions to exit codes and prints. Domain and rendering are pure functions with no I/O. I/O sits behind `typing.Protocol` seams that tests replace with fakes (`RC/src/redmine_cli/render.py:1`, `RC/src/redmine_cli/downloads.py:17-30`, `SC/docs/contributors/python-code-guidelines.md:35-53`).
3. **Named exit codes:** `0` success, `1` business or remote error, `2` usage, configuration or anomaly. SC adds `3` for success with warnings (`RC/src/redmine_cli/cli.py:13-14`, `SC/src/sigd_controlplane/cli/constants/exit_code.py:4-8`).
4. **stdout carries results only; stderr carries everything else** (errors, notices, prompts, logs). Error lines start with the program name (`redmine-cli: error: …`). JSON mode writes valid JSON and nothing else on stdout (`RC/src/redmine_cli/cli.py:57-59`, `SC/src/sigd_controlplane/cli/commands/presenter_utils.py:9-18`).
5. **Help text is the agent's manual.** Output format, file locations, configuration precedence and exit codes are all documented in `--help`, and a test asserts they stay there (`RC/src/redmine_cli/cli.py:109-149`, `RC/tests/test_cli.py:111-116`).
6. **Configuration precedence:** flag > environment variable > XDG config file > default. Only the CLI layer reads configuration. Secrets are never accepted as flags (`RC/src/redmine_cli/config.py:31-50`, `RC/README.md:99`, `SC/docs/rationale/cli_configuration.md:43-44,62-65`).
7. **pytest setup:** run from `pytest.ini` with `--strict-markers --import-mode=importlib`, `pythonpath = src`, and `error::ResourceWarning`. Every test file declares exactly one tier marker through `pytestmark`. Coverage is gated in `scripts/test.sh` (`RC/pytest.ini`, `SC/pytest.ini`, `SC/tests/conftest.py:124-139`).
8. **Network tests stay offline.** The HTTP client is tested against a real `ThreadingHTTPServer` on `127.0.0.1:0`. Higher layers are tested with in-memory fakes, and JSON/HTML fixtures live under `tests/fixtures/` (`RC/tests/test_client.py:16-44`, `RC/tests/fakes.py:7-27`).
9. **Same tooling in both repos:** ruff with `select = ["ALL"]` and strict complexity limits, ruff format, `ty`, prettier, markdownlint-cli2, shfmt and shellcheck, all run through **prek**. The repos also share `scripts/{install,test,lint,format,clean}.sh`, which lint and format only changed files by default, and both keep tool caches under `.cache/` (`RC/scripts/config/ruff.toml`, `RC/.pre-commit-config.yaml`).
10. **Documentation shape:** `README.md` is for humans: install, configure, usage, use from an agent, design decisions, development, "Why not…". `AGENTS.md` is for agents: imperative pointers into `docs/`. `CONTEXT.md` is the glossary. `docs/` is split by audience (`contributors/`, `users/`, `rationale/`, `adr/`, `agents/`). All in English (`RC/README.md`, `SC/AGENTS.md`, `SC/docs/rationale/docs.md:5-31`).

---

## Detailed conventions by area

### 1. Repository and package layout

**Shared:**

- **src layout:** `src/<package_name>/`, with the package name derived from the project name (`redmine-cli` → `redmine_cli`, `sigd-controlplane` → `sigd_controlplane`) (`RC/src/redmine_cli/`, `SC/src/sigd_controlplane/`).
- **Top-level files present in both:** `pyproject.toml`, `uv.lock`, `.python-version`, `pytest.ini` (pytest is configured in its own file, not in `pyproject.toml`), `ruff.toml` (which extends `scripts/config/ruff.toml`), `.pre-commit-config.yaml`, `package.json`, `package-lock.json` and `.npmrc` for prettier and markdownlint, `prettier.config.js`, `.markdownlint-cli2.jsonc`, `.editorconfig`, `.shellcheckrc`, `.config` (a placeholder for VS Code file nesting), `CONTEXT.md`, `README.md` (`git ls-files` in both).
- **`scripts/` layout:** `install.sh`, `test.sh`, `lint.sh`, `format.sh`, `clean.sh`, plus `config/{ruff.toml,variables.ini}`, `shell-functions/` and `util/check-os-deps.sh` (`RC/scripts/`, `SC/scripts/`).
- **No Makefile or justfile in either repo.** The bash scripts in `scripts/` are the task runner (`git ls-files`). TPL has `template_old/Makefile.jinja`, which shows that Makefiles were dropped deliberately.

**RC (small CLI): flat modules, one module per responsibility** (`RC/src/redmine_cli/`):

| Module         | Role                                                                                                                           | Evidence                                    |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------- |
| `cli.py`       | Argument parsing, exception → exit code mapping, printing. Only parses and calls through one seam, `_downloads(args)`.          | `cli.py:17-59`; commit `147dc29` body       |
| `config.py`    | Settings resolution (flag, env, file), `ConfigError`                                                                           | `config.py:1,16,31`                         |
| `client.py`    | HTTP adapter over stdlib urllib, `RedmineError`                                                                                | `client.py:1-33`                            |
| `issue.py`     | Fetching plus pure parsing helpers, with a `JsonClient` Protocol port                                                          | `issue.py:22-23,36-41`                      |
| `render.py`    | "Pure functions, no I/O"                                                                                                       | `render.py:1`                               |
| `downloads.py` | Deep module: one `Downloads(client, base_dir, max_chars)` interface hides the disk layout, the full-vs-summary choice and the downloads | `downloads.py:21-30`; `RC/CONTEXT.md` |

**SC (large CLI): layered, and mixing two layouts as the codebase evolved:**

- `cli/` is the presentation layer: `cli/cli.py` holds the root Typer app, `cli/commands/<group>.py` or `cli/commands/<group>/` hold the commands, and there are `cli/constants/`, `cli/helpers/`, `cli/validators/`, `cli/context.py` and `cli/settings_loader.py` (`git ls-files src/sigd_controlplane/cli`).
- **Presenters are split from commands:** `publish.py` (the command) sits next to `publish_presenter.py` (the output), and `qa.py` next to `qa_presenter.py` (`SC/src/sigd_controlplane/cli/commands/mergin/`).
- **Older code is layered by abstraction:** `core/`, `lib/` and `infrastructure/`.
- **Newer code uses hexagonal bounded contexts:** `mergin/{domain,application,infrastructure}/`, `qa/{application,infrastructure}/`, `reporting/{domain,application,infrastructure}/`. The SC git log shows the migration, for example `fa0fb71 refactor(mergin): move the clean copy into mergin/ and qgis_project/`.
- The rule is written down: "`Presentation (CLI / QGIS UI) → Application → Domain / Ports ← Adapters`", "Abstract external I/O … behind `typing.Protocol` ports", and "Instantiate concrete adapters exclusively at composition roots (CLI commands …, tests)" (`SC/docs/contributors/python-code-guidelines.md:37-51`).
- **`cli/cli.py`, not `main.py` or `__init__.py`:** the name is chosen on purpose (`SC/docs/rationale/cli_package_architecture.md:3-9`).
- **Multi-command structure from the start:** SC assumes the CLI will grow and lays it out that way on purpose, admitting the YAGNI cost (`SC/docs/rationale/cli_package_architecture.md:11-15`).
- **`__init__.py` holds no logic:** only imports, docstrings, constants and re-exports. Package facades go in `api.py` (`SC/docs/contributors/python-code-guidelines.md:10-12`, `SC/docs/rationale/about__init__py_files.md:3`).
- **Zero-shim policy:** no backwards-compatibility re-exports (`SC/docs/contributors/python-code-guidelines.md:13`).
- **Pydantic only at boundaries** (config file, external APIs). The domain uses `dataclasses` (`SC/docs/contributors/python-code-guidelines.md:46,52-53`). RC also uses frozen dataclasses (`RC/src/redmine_cli/config.py:20-23`, `RC/src/redmine_cli/issue.py`).
- **Module-size guardrail:** "If a file already has more than one clear responsibility, create a new module instead" (`SC/AGENTS.md:94-96`).

### 2. CLI library and command structure

| Aspect                        | RC                                                                                                                                                                  | SC                                                                                                                                                                                  |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Library                       | stdlib `argparse` (`RC/src/redmine_cli/cli.py:3`). The README says "No runtime dependencies" (`RC/README.md:11`)                                                    | Typer `>=0.16.1`, locked at 0.23.1, with Click 8.1.3 (`SC/pyproject.toml:16`, `SC/uv.lock`)                                                                                         |
| Entry point                   | `main(argv: list[str] \| None = None) -> int` (`cli.py:17`), script `redmine_cli.cli:main` (`pyproject.toml:27`)                                                    | Typer object `app`, script `sigd_controlplane.cli.cli:app` (`SC/pyproject.toml:45`)                                                                                                 |
| Subcommands                   | `add_subparsers(required=True)` (`cli.py:74`). Each command is built in `_add_<cmd>_command()` and dispatched through `set_defaults(handler=cmd_<name>)` (`cli.py:80-102`) | `app.add_typer(<group>.app, name=…)` per domain (`SC/src/sigd_controlplane/cli/cli.py:100-107`). Nested groups, such as `mergin access show`, live in a group module (`SC/src/sigd_controlplane/cli/commands/mergin/mergin.py:24-31`) |
| Shape                         | `redmine-cli <noun> <ref>` (`issue 1234`, `attachment 501 502`)                                                                                                     | **Domain → Action → Options**, like git and docker. There is always an explicit command and never a default one (`SC/docs/rationale/cli.md:97-103`)                                  |
| Shared options                | A parent parser `common` with `--url`, passed as `parents=[common]` to each subcommand, so the option goes after the subcommand (`cli.py:70-73,83`)                 | Global options on the root `@app.callback()`, so they go before the subcommand: `--config-path`, `--output-mode`, `--on-warning-*` (`SC/src/sigd_controlplane/cli/cli.py:33-63`)    |
| Version                       | `--version` flag (`cli.py:69`)                                                                                                                                      | `version` subcommand (`SC/src/sigd_controlplane/cli/commands/version.py`)                                                                                                           |
| Help                          | Long help kept in module-level constants (`_ISSUE_HELP`, `_EPILOG`) with `RawDescriptionHelpFormatter`. The epilog lists commands, configuration and exit codes (`cli.py:105-149`) | The function docstring is the help text, not `help=` on the decorator (`SC/docs/contributors/cli.md:9`, `SC/docs/rationale/cli.md:21-38`)                                       |
| Mutually exclusive arguments  | `args.parser.error(…)`, which exits with 2 (`cli.py:35-36`)                                                                                                         | `click.exceptions.BadParameter(…, param_hint=…)` (`SC/src/sigd_controlplane/cli/commands/mergin/publish.py`, `_check_publishable`)                                                  |

**Option-naming rules from SC.** Written for Typer, but they apply to any library:

- **Long option names only, no short flags:** `-v` is ambiguous between `--verbose` and `--version`, and short names force early naming decisions (`SC/docs/rationale/cli.md:67-95`). RC follows this too: it has only `--url`, `--issue` and `--version`.
- **The variable name equals the option name**, with no `user_name` ↔ `--name` remapping (`SC/docs/rationale/cli.md:67-86`).
- **Argument vs Option:** use one or two required parameters as positional Arguments and everything else as Options. With more than two required parameters, make them all Options. If everything is optional, use Options throughout (`SC/docs/contributors/cli.md:14-23`).
- **Typer style:** always use the `Annotated[...]` long form (`SC/docs/contributors/cli.md:13-19`, `SC/docs/rationale/cli.md:13-19`).
- **Side-effecting commands get `--dry-run` and `--yes`,** which are combined into a `confirmer` that shows the plan and then stops, proceeds or asks y/N (`SC/src/sigd_controlplane/cli/commands/mergin/publish.py:55-61`, `SC/src/sigd_controlplane/cli/commands/mergin/outcome.py:23-38`).
- **Boolean options in Typer commands:** ruff `FBT002` is ignored under `cli/commands/**` for this reason (`SC/ruff.toml:33`).
- **Environment variables for options:** `typer.Option(envvar=…)` (`SC/src/sigd_controlplane/cli/commands/mergin/mergin.py:45`).

### 3. pyproject, uv, build, Python version, install

Shared, from `RC/pyproject.toml` and `SC/pyproject.toml`:

- **Project metadata:**
  - `license = "MIT"` (an SPDX string).
  - `authors = [{ name = "iCarto", email = "dev@icarto.es" }]`.
  - The `Private :: Do Not Upload` classifier, so the package never reaches PyPI.
  - `readme = "README.md"`.
- **Build backend:**
  - `[build-system] requires = ["uv_build>=0.9.x,<0.1x"]`, `build-backend = "uv_build"`.
  - RC widened the upper bound to `<0.13.0` (`RC/pyproject.toml:31`). SC uses `<0.14.0` (`SC/pyproject.toml:51`).
- **Supply-chain cooldown:** `[tool.uv] exclude-newer = "7 days"` (`RC/pyproject.toml:34-35`, `SC/pyproject.toml:54-55`). SC introduced it in commit `7ec7754 chore: adds cooldown for updating dependencies`.
- **Dependency groups (PEP 735), not extras:**
  - `test = ["pytest==9.0.2", "pytest-cov==7.1.0"]`.
  - `dev = ["ruff==0.14.14", "prek==0.3.0", "ty…", { include-group = "test" }]`.
  - Dev tools are pinned exactly.
  - SC adds `hypothesis`, `ipython`, `ipdb`, `vulture` and `radon`, a `docs` group (`mkdocs-material`) and an `all` group (`SC/pyproject.toml:28-41`).
- **`uv.lock` is committed** in both. SC has recurring `chore: commits uv.lock` commits.
- **Python versions:**
  - The development interpreter is `.python-version` = `3.14.2` in both.
  - The minimum differs: `requires-python = ">=3.12"` in RC (`RC/pyproject.toml:13`) versus `">=3.14"` in SC (`SC/pyproject.toml:13`).
  - SC gives each version concept a single source: `requires-python` is the minimum, `.python-version` the development interpreter (`SC/docs/contributors/python-code-guidelines.md:15-25`).
- **`pyproject.toml` hygiene:**
  - RC's last commit, `b541cf4` ("Removes warning when installing"), dropped the `License :: OSI Approved :: MIT License` classifier because it duplicates the SPDX `license` field, and widened the `uv_build` bound.
  - RC puts the URLs under `[project.urls]` (`RC/pyproject.toml:16-18`). SC and TPL put `homepage` and `repository` directly under `[project]` (`SC/pyproject.toml:11-12`), which are not standard PEP 621 keys. **Copy RC's version, not SC's.**
- **Install for users:** `uv tool install git+https://github.com/iCarto/redmine-cli` (`RC/README.md:7-9`) or `uv tool install git+ssh://git@github.com/iCarto/sigd-controlplane` with a deploy key (`SC/README.md:12-13`).
- **Install for development:** `./scripts/install.sh` installs the Python from `.python-version`, then runs `uv venv --clear`, `uv sync --all-extras`, `npm install`, a prek refresh with `prek install --install-hooks` and `prek validate-config`, and finally `mkdir -p .cache/` (`RC/scripts/install.sh:20-43`).
- **OS prerequisites:** `npm`, `uv`, `shfmt` and `shellcheck` are checked by `scripts/util/check-os-deps.sh` (`RC/scripts/util/check-os-deps.sh:3`, `SC/docs/contributors/setup-environment.md:7-12`).

### 4. Configuration and environment variables

**RC** (`RC/src/redmine_cli/config.py`):

- **Precedence** is `--url` flag > `REDMINE_URL` / `REDMINE_API_KEY` env vars > config file (`config.py:31-50`, `RC/README.md:46`).
- **File location:** `$XDG_CONFIG_HOME/redmine-cli/config.ini`, falling back to `~/.config/…`. The file is INI read with `configparser`, using a `[default]` section (`config.py:26-28,53-66`).
- **Secrets:**
  - The key can come from `api_key_cmd`, a command that prints it (for example `keyring get …`) (`config.py:69-84`, `RC/README.md:38-44`).
  - A warning goes to stderr if a file holding a key is readable by others (`config.py:61-65`).
  - There is deliberately **no `--api-key` flag**, so the key never lands in shell history (`RC/README.md:99`).
  - Secrets never appear in error messages (`RC/src/redmine_cli/client.py:1`, asserted in `RC/tests/test_cli.py:51`).
- **Errors:** `ConfigError` messages include a fix hint (`config.py:16-17,36-49`).

**SC:**

- **File:** YAML at `typer.get_app_dir("sigd-controlplane")/config.yaml`, which respects `XDG_CONFIG_HOME`. A global `--config-path` overrides it (`SC/src/sigd_controlplane/cli/settings_loader.py:16-20`, `SC/docs/rationale/cli_configuration_typer_get_app_dir.md`).
- **Management commands:** `config init` writes a template and `config validate` checks a hand-edited file (`SC/README.md:45-65`).
- **Inversion of control:**
  - "The CLI is the only one that reads config files". The loader lives in `cli/settings_loader.py`, and the schema (`AppSettings`) in `lib/models/`.
  - The library receives a settings object, and the core receives plain values (`SC/docs/rationale/cli_configuration.md:39-55`).
  - `pydantic.SecretStr` holds secrets (`SC/src/sigd_controlplane/lib/models/app_settings.py:7`).
- **Data and state:** `~/.local/share/sigd-controlplane/` holds tool-managed data (`SC/README.md:55`).
- **Precedence** follows the same documented flow as RC: flags > env > file > defaults (`SC/docs/rationale/cli_configuration.md:62-65`).
- **Runtime context:** immutable settings and mutable `AppState` are kept apart in a `CLIContext` stored on the root Typer context (`SC/src/sigd_controlplane/cli/context.py:17-40`).

### 5. Output conventions

- **stdout is for results only.**
  - RC prints the Markdown, or one downloaded path per line (`RC/src/redmine_cli/cli.py:30,43-44`).
  - SC writes JSON payloads with `emit_json_payload` to stdout and human notices with `emit_notice` to stderr, whatever the output mode (`SC/src/sigd_controlplane/cli/commands/presenter_utils.py:9-18`).
- **Error format** is `prog: error: <message>` on stderr, matching argparse's own style (`RC/src/redmine_cli/cli.py:57-59`). Warnings use `prog: warning: …` (`RC/src/redmine_cli/config.py:62-65`).
- **JSON mode (SC only):**
  - A global `--output-mode text|json`, which can also be set in the config file (`SC/src/sigd_controlplane/cli/cli.py:37-58`, `SC/src/sigd_controlplane/lib/models/cli_settings.py:6-14`).
  - Presenters branch on it (`SC/src/sigd_controlplane/cli/commands/qa_presenter.py:15-17`).
  - Commands for which JSON makes no sense document that they ignore it: "Text only, on stdout; the global `--output-mode` does not change it." (`SC/src/sigd_controlplane/cli/commands/mergin/publish_presenter.py:3`).
- **Rich for tables** (`Console().print(table)`), and **Rich on stderr for validation messages** (`SC/src/sigd_controlplane/cli/commands/mergin/access_show_presenter.py:38`, `SC/src/sigd_controlplane/cli/helpers/validation_output.py:22`).
- **Agent-oriented output contract (RC), directly relevant to webharvest ticket 04:**
  - The full output is always written to disk at `/tmp/redmine/<id>/issue.md`.
  - If it is over 25 000 characters, stdout gets a summary plus the file path, "so agent tools do not truncate it" (`RC/README.md:97`, `RC/src/redmine_cli/downloads.py:12-13,32-41`).
  - The output begins with an HTML-comment legend explaining its own format (`RC/src/redmine_cli/render.py` `LEGEND`).
  - Download directories are created with mode `0o700`, and partial downloads are written as `.part` and atomically renamed (`RC/src/redmine_cli/downloads.py:69-72`, `RC/src/redmine_cli/client.py:51-54`).
- **The TPL rationale (untracked work in progress) states the intended model:**
  - Library and core never print. They log through a `NullHandler` logger, return data structures and raise exceptions.
  - The CLI writes results to stdout and messages and logs to stderr.
  - In JSON mode stdout is "valid JSON and nothing else", and errors should be structured JSON on stderr.
  - It also floats `--verbosity <level>` acting on stderr only, and admits "Tampoco me convence esta arquitectura" ("I am not convinced by this architecture either"), so it is not settled (`TPL/template/docs/rationale/cli_output_and_logging.md:11,22-24,105-108,131,146`).

### 6. Exit codes

- **RC:** `EXIT_ERROR = 1` (Redmine or network error) and `EXIT_USAGE = 2` (usage or configuration error) as module constants. argparse's own usage errors also exit with 2. The codes are listed in `--help` ("exit codes: 0 ok, 1 Redmine/network error, 2 usage or configuration error") (`RC/src/redmine_cli/cli.py:13-14,149`).
- **SC:**
  - `class ExitCode(IntEnum)` with `SUCCESS = 0`, `BUSINESS_ERROR = 1`, `ANOMALY = 2` (invalid config, invalid parameters or an internal error) and `WARNING = 3` (success with warnings, only when `--on-warning-non-zero-code` is set) (`SC/src/sigd_controlplane/cli/constants/exit_code.py:4-8`, `SC/docs/rationale/cli_exit_code.md:7-10`).
  - `--on-warning-abort` stops on the first warning with `BUSINESS_ERROR` (`SC/docs/rationale/cli_exit_code.md:14-15`).
  - The rule is "no magic values": codes live in an enum in `cli/constants/exit_code.py` (`SC/docs/rationale/cli_exit_code.md:27`).
  - `WARNING` used to be 1 and was moved to 3 so scripts can tell it apart (`SC` commit `0c32754`).
- **Server answers vs anomalies (SC):** a refusal (not found, refused) is `BUSINESS_ERROR`, while any other failure of the remote is `ANOMALY` (`SC/src/sigd_controlplane/cli/commands/mergin/outcome.py:20,50-60`). RC maps every remote failure to 1.

### 7. Logging

- **RC has no `logging` at all.** It writes directly to stderr (`grep` finds no `logging` in `RC/src`).
- **SC uses logging sparingly:**
  - Only two modules declare `logger = logging.getLogger(__name__)` (`SC/src/sigd_controlplane/lib/etl/push_feedback_to_mergin.py:26`, `SC/src/sigd_controlplane/mergin/infrastructure/mergin_client_admin.py:86`).
  - No module configures handlers (`grep basicConfig|RichHandler` finds nothing).
  - A `log_path` setting exists (`SC/src/sigd_controlplane/lib/models/app_settings.py:186`) but nothing uses it beyond the model **(unverified whether anything reads it at runtime; grep finds no reader)**.
- **Written rule:** "In application/CLI boundaries, report unexpected failures using `logger.error` or `logger.warning`, never bare `print`" (`SC/docs/contributors/python-code-guidelines.md:60`). In practice the CLI uses `typer.echo(err=True)` for user-facing notices.
- **Conclusion:** there is no established logging convention. The intended one (TPL rationale) is a library logger with `NullHandler`, and the CLI configures a stderr handler whose level is set by a verbosity flag.

### 8. Error handling

- **Each layer raises domain-specific exceptions** carrying a user-ready message: `ConfigError`, `RedmineError(status=…)`, `IssueRefError(ValueError)` (`RC/src/redmine_cli/config.py:16`, `RC/src/redmine_cli/client.py:17-22`, `RC/src/redmine_cli/issue.py:18`).
- **Low-level exceptions are translated at the adapter boundary** with `raise … from None`, so tracebacks and secrets never leak (`RC/src/redmine_cli/client.py:60-67`).
- **The CLI catches only known types** and maps them to exit codes. Anything else propagates as a traceback, which is a bug (`RC/src/redmine_cli/cli.py:20-25`). SC does the same with context managers (`mergin_errors_to_exit`, `_publish_errors_to_exit`) that `emit_notice(...)` and then `raise typer.Exit(code=ExitCode.…)` (`SC/src/sigd_controlplane/cli/commands/mergin/publish.py:81,99-118`).
- **Written rules:** catch specific exceptions, never use bare `except`, always use context managers for resources, and use guard clauses (`SC/docs/contributors/python-code-guidelines.md:55-66`).
- **Checks that need no network run before any network work or prompt**, so `--help` or a wrong option never triggers I/O (`SC/src/sigd_controlplane/cli/commands/mergin/publish.py`, `_check_publishable`, and the comment in `SC/src/sigd_controlplane/cli/commands/mergin/mergin.py:52-53`).

### 9. Testing

Shared `pytest.ini` (`RC/pytest.ini:1-15`, `SC/pytest.ini:1-19`):

```ini
[pytest]
python_files = test_*.py
cache_dir = .cache/.pytest_cache
addopts = --strict-markers --import-mode=importlib
markers =
    unit: marks pure unit tests with no external dependencies
    cli: marks CLI command tests driven through main()
testpaths = "tests"
pythonpath = ["src"]
filterwarnings =
    error::ResourceWarning
    once::DeprecationWarning
    once::PendingDeprecationWarning
```

- **Tier markers:**
  - RC has `unit` and `cli`. SC has `unit`, `cli`, `integration` and `e2e` (`SC/pytest.ini:5-9`).
  - Each file declares `pytestmark = pytest.mark.<tier>` after its imports (`RC/tests/test_cli.py:10`, `RC/tests/test_client.py:11`).
  - SC **enforces exactly one tier per test** with a `pytest_collection_modifyitems` hook that raises `pytest.UsageError` (`SC/tests/conftest.py:20,124-139`, `SC/docs/contributors/testing.md:22-28`).
- **Test layout:**
  - RC is flat: `tests/test_<module>.py`, plus `tests/fixtures/*.json`, `tests/helpers.py` (fixture loaders and builders), `tests/fakes.py` (fake adapters) and a small `conftest.py` with only fixtures (`RC/tests/`). Commit `ac37f90` moved "helpers out of conftest".
  - SC mirrors the packages, `tests/<codebase>/<package path>/test_<module>.py`, with shared `tests/support/`, `tests/helpers/` and `tests/fixtures/`. An `__init__.py` goes in every test folder, and CLI tests are named `tests/controlplane/cli/test_<group>_cli.py` (`SC/docs/contributors/testing.md:30-50`).
- **CLI tests:**
  - RC calls `cli.main([...])` directly, asserts the returned exit code and reads `capsys` for stdout and stderr. It swaps in fakes by monkeypatching the single seam `cli._downloads` (`RC/tests/test_cli.py:20-57`).
  - SC uses `typer.testing.CliRunner(mix_stderr=False)` and monkeypatches the adapter factory at the composition root (`SC/tests/controlplane/cli/test_mergin_cli.py:30,73`). `mix_stderr` belongs to the Click 8.1 API (SC locks Click 8.1.3); in Click ≥ 8.2 it was removed **(unverified here)**.
- **What CLI tests assert:** the exit code, the key output message, and the behaviour of each branch (`SC/docs/contributors/testing.md:125-133`).
- **Environment isolation:** an autouse fixture sets `XDG_CONFIG_HOME` to `tmp_path` and sets or clears the env vars (`RC/tests/test_cli.py:13-17`, `RC/tests/test_config.py`).
- **Network mocking:**
  - RC runs a **real local HTTP server** (`ThreadingHTTPServer(("127.0.0.1", 0), Handler)` in a daemon thread) to test status codes, headers, the no-leak guarantee, atomic downloads, and an unreachable port (`127.0.0.1:9`) (`RC/tests/test_client.py:16-100`).
  - Above the client, RC uses an in-memory `FakeClient` keyed by path that records calls (`RC/tests/fakes.py:7-27`).
  - SC monkeypatches `urllib.request.urlopen` with a fake response (`SC/tests/controlplane/lib/monitoring/test_healthchecks.py:18,30-55`) and uses in-memory adapters such as `InMemoryMerginAdmin` (`SC/tests/support/fake_mergin_admin.py`).
- **Opt-in e2e:** e2e tests are opt-in and gated by an env var such as `RUN_SYNC_SIRH_E2E=1`. They are excluded from the default suite (`-m "not e2e"`) and from hooks (`SC/docs/contributors/testing.md:135-139`, `SC/scripts/test.sh:83`).
- **Coverage gate in `scripts/test.sh`:** `--cov=src/<pkg> --cov-report=term-missing:skip-covered --cov-fail-under=N`, with N = 85 in RC and N = 90 in SC (`RC/scripts/test.sh:28,57-61`, `SC/scripts/test.sh:32,84-90`). SC has a written ratcheting policy: never lower the threshold, raise it in small steps (`SC/docs/contributors/testing.md:91-104`).
- **Other test practices:**
  - Arrange-Act-Assert, with in-memory adapters preferred over filesystem I/O (`SC/docs/contributors/python-code-guidelines.md:67-70`).
  - "Every behavior change MUST include tests" (`SC/AGENTS.md:90`).
  - SC also uses Hypothesis property tests (`SC/tests/controlplane/lib/validate_structure/test_validator_hypothesis.py`).

### 10. Lint, format, type-check, pre-commit

- **ruff, with an identical base config** in `scripts/config/ruff.toml`, which the root `ruff.toml` extends. SC's copy only adds Django-specific ignores (`diff` of the two files).
  - Line length 88 and `select = ["ALL"]`, with `D1` (missing docstrings), `TC`, `FIX` and the formatter-conflict rules ignored. When docstrings exist they follow the Google convention.
  - `skip-magic-trailing-comma = true` and isort `lines-after-imports = 2`.
  - All relative imports are banned except in `__init__.py`.
  - The limits are strict: mccabe `max-complexity = 6`, pylint `max-args = 4`, `max-branches = 5`, `max-locals = 5`, `max-statements = 30`.
  - `fix = true`, and the cache goes to `.cache/.ruff_cache` (`RC/scripts/config/ruff.toml:1-121`).
- **Project-level ruff ignores:** `ANN`, `ERA`, `TRY003`, `EM101`/`EM102` and `DTZ`. `known-first-party` is set to the package, and `T201` (print) is allowed only in the CLI module (`RC/ruff.toml:6-23`, `SC/ruff.toml:12-33`).
- **ty is in the dev group in both repos.** SC's `lint.sh` runs it, scoped to its QGIS runtime paths. RC's `lint.sh` does not run ty (`diff` of the two `lint.sh` files, `SC/scripts/lint.sh` "TY" block).
- **pre-commit through prek** (`prek==0.3.0`), with hooks for:
  - `check-merge-conflict` and `check-added-large-files --maxkb=1024`;
  - `ruff-check --fix` and `ruff-format` (rev v0.14.14);
  - local prettier (md, json and yaml), markdownlint-cli2, shfmt and shellcheck.
  - The tests do **not** run in hooks: the `tests-fast` hook is commented out (`RC/.pre-commit-config.yaml:1-84`, `SC/docs/contributors/testing.md:141-143`).
  - SC adds `default_install_hook_types: [pre-commit, pre-push]` and pre-push hooks for slow checks (`SC/.pre-commit-config.yaml:2-3,97-105`).
- **Scripts act on changed files only by default,** taken from untracked, modified and staged files in `git status --porcelain`. `--all` covers the whole tree, and `format.sh --quiet` is the form agents use (`RC/scripts/lint.sh:9,79-102`, `RC/scripts/format.sh:16-17`, `SC/AGENTS.md:60-66`).
- **Formatting rules:**
  - `.editorconfig`: LF line endings, 4 spaces, and trailing whitespace kept in Markdown.
  - markdownlint extends the prettier style, allowing inline HTML and bare URLs (`SC/.markdownlint-cli2.jsonc`).

### 11. Documentation conventions

- **`README.md` (human entry point):**
  - RC's sections are Install (`uv tool install`), Configure, Usage with an output example, **Using it from an agent** (a copy-pasteable prompt), **Design decisions**, Development (the four scripts), **Why not…** (alternatives considered) and License (`RC/README.md:5-117`).
  - SC is longer and partly in Spanish (`SC/README.md`).
- **`AGENTS.md` (agent entry point).** RC has none, nor any `CLAUDE.md`. SC's has these sections (`SC/AGENTS.md`):
  - project context;
  - MUST-read pointers;
  - Repository Structure;
  - Workflow (`uv` not pip, then change → test → `format.sh --quiet` → `lint.sh` → `test.sh`);
  - Commands;
  - Architecture & Code Guidelines, pointing to `@docs/contributors/python-code-guidelines.md` and `@docs/contributors/testing.md`;
  - Testing guardrails;
  - Working rules (verify before documenting, one topic one owner, be proactive, ask clarifying questions);
  - Agent skills (issue tracker, triage labels, domain docs).
- **AGENTS.md style:** it uses imperative pointers ("MUST read X before Y") rather than duplicating content (`SC/docs/rationale/docs.md:5-12`).
- **`CONTEXT.md` (glossary) in both:**
  - Each entry has a bold term, a definition and an `_Avoid_:` list of synonyms (`RC/CONTEXT.md`).
  - SC's AGENTS.md says "MUST read `CONTEXT.md` before naming a domain concept" (`SC/AGENTS.md:17`).
- **`docs/` is split by audience** (Diátaxis style): `contributors/` for people writing code, `devs/` for people using it programmatically, `users/` for end users, and `rationale/` for decisions. Topic folders such as `adr/`, `agents/` and `references/` sit alongside (`SC/docs/rationale/docs.md:14-27`).
- **"One topic, one owner"** is backed by an ownership table (`SC/docs/rationale/docs.md:29-60`).
- **Work history stays out of `docs/`:** prompts, plans and per-issue notes live in `.scratch/` and git, not in `docs/` (`SC/docs/rationale/docs.md`, "Work history").
- **`docs/agents/{issue-tracker,triage-labels,domain}.md`** describe the `.scratch/<feature>/issues/NN-slug.md` tracker (`SC/docs/agents/issue-tracker.md`). webharvest already has the first two.
- **Agent tooling in SC:**
  - `.agents/skills/<name>/SKILL.md`, symlinked from `.claude/skills/` (`SC/.claude/skills/release -> ../../.agents/skills/release`);
  - `skills-lock.json` for third-party skills;
  - `.mcp.json`.
- **Language:** everything is in English, except some older Spanish rationale files in SC (`SC/AGENTS.md:86`, `SC/docs/rationale/docs.md:31`).

### 12. Other distinctive conventions

- **Commit messages differ:**
  - SC uses Conventional Commits with scopes: `feat(mergin): …`, `refactor(plugin): …`, `docs(…)`, `fix`, `chore`, `test` and `build` (113 feat, 102 docs and 80 refactor commits). It follows a "feat, then `refactor: apply the review of …`" rhythm.
  - RC uses plain imperative or descriptive subjects ("Extract Downloads module…") with explanatory bodies (`git log` in both).
- **Review loop:** each feature is followed by "apply the review" or "Address review findings" commits (SC `5b2049d`, `853fdb1`; RC `ac37f90`).
- **Generated sources:** SC was generated with Copier from `readi-python-cli-template` (`SC/.copier-answers.yml`). RC was hand-adapted from SC.
- **`__version__`:**
  - RC reads it from installed metadata with `importlib.metadata.version("redmine-cli")` (`RC/src/redmine_cli/__init__.py:1-7`).
  - SC hardcodes `__version__ = "0.0.1"` and `__project_name__` in `__init__.py` (`SC/src/sigd_controlplane/__init__.py:3-4`). That value **has drifted** from `version = "0.3.0"` in `SC/pyproject.toml:3`, so the `version` command prints the wrong number.
- **`.cache/` holds every tool cache** (pytest, ruff, prek) and is gitignored (`RC/pytest.ini:3`, `RC/scripts/config/ruff.toml:7`, `RC/.gitignore:223-224`). **`scripts/clean.sh --all` runs `rm -rf .cache`** (`RC/scripts/clean.sh:38-43`). The webharvest map plans to keep benchmark HTML snapshots in a gitignored `.cache/`, so those snapshots would be wiped by `clean.sh --all`. See the decisions below.
- **Safety-first agent CLI design (RC):**
  - The CLI never prints raw API responses, because they can contain keys.
  - It downloads only from the configured origin.
  - It has no secret flags (`RC/README.md:94-99`, `RC/src/redmine_cli/client.py:43-54`).

---

## Decisions for the human

Each item lists both options and a recommendation for webharvest. webharvest will have runtime dependencies (trafilatura and markitdown today, possibly Playwright), a small command surface, and LLM agents as its main consumers. That puts it closest to **RC's genre**, while SC carries the **documented house rules**.

| #   | Topic                       | RC                                                       | SC                                                                                          | Recommendation for webharvest                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| --- | --------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | **CLI library**             | argparse (stdlib)                                        | Typer, with Rich and Click                                                                  | **argparse**, following RC: same genre (an agent-facing CLI that turns content into Markdown), plain-text `--help` that documents the output contract, `main(argv) -> int` tested without a runner, and fewer dependencies for `uv tool install`. Choose Typer if you want every one of your CLIs on the template stack; then apply SC's rules (`Annotated`, docstring help, long options only).                                                                                                                                                                               |
| D2  | **Package layout**          | Flat modules with Protocol seams                         | `cli/cli.py` plus `cli/commands/…` and hexagonal `domain/application/infrastructure`         | **RC's flat layout with SC's dependency rule**: one `cli.py` (parse, wire, map errors to exit codes, print) and focused modules (`fetch`, `discover`, `extract`, `diagnostics`, `render`, `harvest`), with I/O behind Protocols. Move to SC's `cli/commands/` layout only if there are more than about three subcommands.                                                                                                                                                                                                                                                         |
| D3  | **Minimum Python**          | `>=3.12`                                                 | `>=3.14`                                                                                    | **`>=3.12`**, with `.python-version` 3.14.2. Extractor libraries may lag on 3.14 (whether trafilatura and markitdown support 3.14 is **unverified**; check in ticket 06).                                                                                                                                                                                                                                                                                                                                                                                                    |
| D4  | **Exit codes**              | 0 / 1 (remote) / 2 (usage, config)                       | `ExitCode` IntEnum 0 / 1 / 2 / 3 (`WARNING`), with `--on-warning-non-zero-code` and `--on-warning-abort` | **SC's `ExitCode` IntEnum**, because partial harvests (some pages failed, suspected loss) are exactly what `WARNING = 3` is for. Settle the flag names and whether warnings exit 0 or 3 by default in ticket 04.                                                                                                                                                                                                                                                                                                                                                            |
| D5  | **Machine-readable output** | None; text plus a file on disk                           | Global `--output-mode text\|json`                                                           | **`--output-mode text\|json`**, reusing the only name that has shipped. Settle the payload in ticket 04. Keep RC's pattern of writing the full output to disk and printing a capped summary plus paths, so agent tools do not truncate it.                                                                                                                                                                                                                                                                                                                                  |
| D6  | **Where global options go** | Parent parser: after the subcommand (`cmd --url X`)      | Root callback: before the subcommand (`--output-mode json cmd`)                             | **After the subcommand** (RC's parent-parser pattern), which is easier for agents to compose.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| D7  | **Configuration**           | XDG INI, env vars, a flag, `*_cmd` for secrets           | YAML with pydantic, `--config-path`, `config init` and `config validate`                    | **No config file in v1**: flags plus `WEBHARVEST_*` env vars (user agent, rate limit, Chrome path), with documented precedence. If a file is needed later, use XDG `config.toml` read with stdlib `tomllib`, loaded in the CLI layer only (SC's inversion-of-control rule).                                                                                                                                                                                                                                                                                                  |
| D8  | **Version source**          | `importlib.metadata`, with a `--version` flag            | Hardcoded `__version__` (it drifted), with a `version` subcommand                           | **`importlib.metadata` with a `--version` flag.** Do it without the `try/except` in `__init__.py` (SC forbids exception handling there), because `uv sync` always installs the project.                                                                                                                                                                                                                                                                                                                                                                                       |
| D9  | **Test tiers**              | `unit`, `cli`                                            | `unit`, `cli`, `integration`, `e2e`, with an exactly-one enforcement hook                   | **`unit`, `cli`, `integration`, plus an opt-in `network` tier for live URLs**, gated by an env var such as `RUN_NETWORK_TESTS=1` and excluded from the default run. Adopt SC's enforcement hook. Treat the benchmark as a separate script or tool, not as tests.                                                                                                                                                                                                                                                                                                              |
| D10 | **Coverage threshold**      | 85                                                       | 90, with a ratchet policy                                                                   | **90 with the ratchet.** The codebase is new and mostly pure logic.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| D11 | **Test layout**             | Flat `tests/test_<module>.py` with `fakes.py` and `helpers.py` | Mirrors packages, with `tests/support/`                                               | **Flat (RC)** while the package is flat, with minimal hand-reduced HTML fixtures under `tests/fixtures/<pattern>/`. HTTP is tested against a local `ThreadingHTTPServer` that serves statuses, redirects, challenge pages and slow responses.                                                                                                                                                                                                                                                                                                                                |
| D12 | **ty in `lint.sh`**         | In dev deps but not run                                  | Run, on scoped paths                                                                        | **Run `uv run ty check` on `src/` in `lint.sh`.** It is cheap and catches what `ANN` being ignored lets through.                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| D13 | **Dev extras**              | Minimal                                                  | Adds hypothesis, ipython, ipdb, vulture, radon and mkdocs                                   | **Minimal**, adding `hypothesis` only if property tests pay off, for example in URL normalisation or loss detection.                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| D14 | **Docs set**                | README and CONTEXT.md, no AGENTS.md                      | AGENTS.md, README, CONTEXT.md and a full `docs/` tree                                       | **Both:** an `AGENTS.md` shaped like SC's (structure, workflow, commands, pointers, testing guardrails, working rules, agent skills), a README shaped like RC's (install, usage, *using it from an agent*, design decisions, *why not…*), `CONTEXT.md`, `docs/contributors/{python-code-guidelines,testing,cli}.md` adapted from SC and in English, and `docs/adr/`.                                                                                                                                                                                                              |
| D15 | **Commit style**            | Plain imperative subjects with bodies                    | Conventional Commits with scopes                                                            | **Conventional Commits** (SC), since this is the repo with the most history. If you prefer, align with `database-diff-tools`' plane prefixes instead; it is your call.                                                                                                                                                                                                                                                                                                                                                                                                       |
| D16 | **Scaffolding**             | Hand-copied from SC                                      | Generated with Copier from TPL                                                              | **Copy the tooling files from RC** (the latest versions, with the `pyproject.toml` fixes) rather than running Copier. TPL is mostly uncommitted, Typer-only, and has older pins (pytest 8.3.2, `requires-python >=3.13`, `uv_build <0.10.0`).                                                                                                                                                                                                                                                                                                                               |
| D17 | **Corpus snapshots location** | —                                                      | —                                                                                           | The house convention treats `.cache/` as disposable tool cache, and `clean.sh --all` deletes it. **Keep the HTML snapshots in a dedicated gitignored folder** (for example `corpus/snapshots/`), or exclude a `.cache/corpus/` subfolder from `clean.sh`.                                                                                                                                                                                                                                                                                                                    |
| D18 | **Distribution**            | `uv tool install git+https://…`                          | `uv tool install git+ssh://…` with a deploy key                                             | **`uv tool install git+https://github.com/<owner>/webharvest`** for consumers, and **`uv tool install --editable .`** during development so `database-diff-tools` and `deep-research` pick up changes immediately. The webharvest repo has no commits or remote yet; decide its visibility (this is the open "Distribution" item in the map).                                                                                                                                                                                                                                  |
| D19 | **HTTP client**             | stdlib `urllib`                                          | stdlib `urllib` (healthchecks)                                                              | Both precedents use the stdlib. webharvest needs redirect chains, final URLs, headers and precise DNS, TLS and timeout diagnostics, where `httpx` may be clearer. **Decide in ticket 06 or the fetch-layer slice**, and keep the client behind a Protocol either way.                                                                                                                                                                                                                                                                                                       |
| D20 | **Logging**                 | None                                                     | Barely used; the TPL rationale is unfinished                                                | Library modules use `logging.getLogger(__name__)` and never print. The CLI attaches one stderr handler, quiet by default, with a long-form `--verbosity` or `--log-level` option. **Confirm the flag name**; neither repo has shipped one.                                                                                                                                                                                                                                                                                                                                    |

---

## Suggested skeleton for webharvest

```text
webharvest/
├── AGENTS.md                      # SC shape: structure, workflow, commands, pointers, guardrails, working rules, agent skills
├── CONTEXT.md                     # glossary: Harvest, Page, Diagnostic, Extractor, Escalation, Snapshot … (_Avoid_: lists)
├── README.md                      # RC shape: Install, Usage, Output, Using it from an agent, Design decisions, Development, Why not…
├── LICENSE
├── pyproject.toml
├── uv.lock                        # committed
├── .python-version                # 3.14.2
├── pytest.ini
├── ruff.toml                      # extends scripts/config/ruff.toml; T201 allowed only in src/webharvest/cli.py
├── .pre-commit-config.yaml        # copied from RC
├── .editorconfig  .markdownlint-cli2.jsonc  .shellcheckrc  .npmrc  .config
├── package.json  package-lock.json  prettier.config.js
├── .gitignore                     # add .cache/, node_modules/, .coverage, corpus snapshots dir
├── scripts/
│   ├── install.sh  test.sh  lint.sh  format.sh  clean.sh      # from RC; lint.sh + ty; test.sh with --network opt-in
│   ├── config/{ruff.toml,variables.ini}
│   ├── shell-functions/{console_output_helpers.sh,spinner.sh}
│   └── util/check-os-deps.sh
├── docs/
│   ├── agents/{issue-tracker,triage-labels,domain}.md
│   ├── contributors/{python-code-guidelines,testing,cli}.md   # adapted from SC, English
│   ├── users/                     # only if README outgrows itself
│   └── adr/
├── src/webharvest/
│   ├── __init__.py                # __version__ = importlib.metadata.version("webharvest"); nothing else
│   ├── cli.py                     # argparse; main(argv) -> int; ExitCode mapping; help/epilog = agent manual
│   ├── exit_code.py               # class ExitCode(IntEnum): SUCCESS=0, BUSINESS_ERROR=1, ANOMALY=2, WARNING=3
│   ├── config.py                  # flag > WEBHARVEST_* env > defaults; frozen dataclass Settings
│   ├── fetch.py                   # HTTP adapter (Protocol `Fetcher`); typed FetchError with diagnostic code
│   ├── discover.py                # sitemap / robots / iframe / link discovery (pure over fetched HTML)
│   ├── extract.py                 # extractor adapters (Protocol `Extractor`); subprocess for non-Python ones
│   ├── diagnostics.py             # pure: loss detection, WAF/challenge/JS-rendered classification
│   ├── render.py                  # pure: Markdown + frontmatter, manifest payload
│   └── harvest.py                 # deep module: Harvest(fetcher, extractors, out_dir, …) — the CLI's single seam
└── tests/
    ├── __init__.py
    ├── conftest.py                # tier-enforcement hook (from SC) + shared fixtures only
    ├── fakes.py                   # FakeFetcher / FakeExtractor (in-memory, record calls)
    ├── helpers.py                 # load_fixture(), builders
    ├── fixtures/<pattern>/*.html  # minimal hand-reduced HTML per failure pattern
    ├── test_cli.py                # pytestmark = cli; main([...]) + capsys; exit codes; --help contract
    ├── test_fetch.py              # pytestmark = integration; local ThreadingHTTPServer on 127.0.0.1:0
    ├── test_diagnostics.py        # pytestmark = unit
    └── test_render.py             # pytestmark = unit
```

**`pyproject.toml`**, combining RC's fixed metadata with SC's dependency groups:

```toml
[project]
name = "webharvest"
version = "0.1.0"
description = "Faithful web-to-Markdown harvesting for LLM agents, with explicit diagnostics."
readme = "README.md"
license = "MIT"
authors = [{ name = "iCarto", email = "dev@icarto.es" }]   # confirm author for this repo
classifiers = [
    "Programming Language :: Python :: 3",
    "Environment :: Console",
    "Private :: Do Not Upload",
]
requires-python = ">=3.12"
dependencies = [
    # extractor stack decided in ticket 06 (e.g. "trafilatura>=…", "markitdown>=…")
]

[project.urls]
homepage = "https://github.com/<owner>/webharvest"
repository = "https://github.com/<owner>/webharvest"

[dependency-groups]
test = ["pytest==9.0.2", "pytest-cov==7.1.0"]
dev = ["ruff==0.14.14", "prek==0.3.0", "ty>=0.0.24", { include-group = "test" }]

[project.scripts]
webharvest = "webharvest.cli:main"

[build-system]
requires = ["uv_build>=0.9.0,<0.13.0"]
build-backend = "uv_build"

[tool.uv]
exclude-newer = "7 days"
```

**`pytest.ini`:**

```ini
[pytest]
python_files = test_*.py
cache_dir = .cache/.pytest_cache
addopts = --strict-markers --import-mode=importlib -m "not network"
markers =
    unit: pure logic, no I/O
    cli: CLI behaviour driven through main()
    integration: real adapters against local resources (local HTTP server, filesystem, subprocess extractors)
    network: live internet; opt-in (RUN_NETWORK_TESTS=1 ./scripts/test.sh --network)
testpaths = tests
pythonpath = src
filterwarnings =
    error::ResourceWarning
    once::DeprecationWarning
    once::PendingDeprecationWarning
```

**`cli.py` shape** (RC's pattern with SC's `ExitCode`):

```python
def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)          # argparse usage errors exit 2 == ExitCode.ANOMALY
    try:
        return args.handler(args)                   # handlers return ExitCode (WARNING on partial harvest)
    except FetchError as e:                         # remote/business failure
        return _fail(str(e), ExitCode.BUSINESS_ERROR)
    except ConfigError as e:
        return _fail(str(e), ExitCode.ANOMALY)

def _fail(message: str, code: ExitCode) -> int:
    print(f"webharvest: error: {message}", file=sys.stderr)
    return code
```
