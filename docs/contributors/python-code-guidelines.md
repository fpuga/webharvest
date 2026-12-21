# Python Code Guidelines

Core rules for human contributors and AI agents. Prioritize clarity and maintainability over cleverness.

## Code Style & Types

- **Modern type hints**: MUST annotate all function signatures.
  - Use `T | None` for nullable types.
  - Avoid `Any` unless strictly necessary.
- **Clean `__init__.py`**: ONLY imports, docstrings, constants and re-exports. `src/webharvest/__init__.py` holds only its docstring and `__version__`, read from the installed metadata.
  - NEVER define functions, classes, exception handling, or dynamic `__getattr__` in `__init__.py`.
- **Module docstrings are the module map**: every module and package of `src/webharvest/` starts with a docstring whose first line says what it is for, in one sentence: the concept it owns, in `CONTEXT.md`'s terms when the glossary has one, a colon, and what it does (`"""The gate: whether a response holds a page to extract, before parsing it.`). References go in the body. ruff `D100` and `D104` require the docstring (`ruff.toml`); the review checks its first line.
- **Reasons in the code, decisions in ADRs**: code and tests say the reason for a choice in their own words, and a decision that needs more is an ADR, which a docstring's body may cite. They cite no ticket, because a ticket is a dated record that the code outgrows: `./scripts/lint.sh` fails on one in `src/` or `tests/`. The output contract is cited by its owner, `webharvest help <topic>`.
- **Zero-Shim Policy**: Do not keep deprecated re-export shims or backwards-compatibility aliases. Update callers directly to import from where code belongs.
- **Lint and types**: ruff with `select = ["ALL"]` and strict complexity limits (`scripts/config/ruff.toml`, extended by `ruff.toml`), and `ty`, which blocks in `./scripts/lint.sh`. When a limit trips, split the function; do not raise the limit.

## Python Versions

Each version concept has a single source. Other documents should link here instead of repeating the numbers.

| Concept                 | Source                                | What derives from it                           |
| ----------------------- | ------------------------------------- | ---------------------------------------------- |
| Minimum                 | `requires-python` in `pyproject.toml` | ruff target, `uv.lock`                         |
| Development interpreter | `.python-version`                     | `uv python install`, `uv venv`, the test suite |

The tests run on the development interpreter only.

The package version also has a single source: `version` in `pyproject.toml`, bumped by hand only when the human cuts a release, with a `vX.Y.Z` git tag (PEP 440 pre-releases such as `0.2.0a1` while webharvest is a prototype). Until it leaves the prototype stage, a change to the output contract does not bump it by itself.

## Architecture & Layering

- **Flat modules with one dependency rule**:
  - `cli.py` is the package's composition root and the only module that reads configuration (flags and `WEBHARVEST_*` environment variables), prints, builds the adapters over the network and processes (see below), and maps exceptions to exit codes.
  - Every other module never prints, and receives its network and process adapters from its caller (see Seams & Dependency Injection below).
  - Move to subpackages past about three subcommands, or when a module grows past about 400 lines. The first one was `harvest/`, when discovery took `harvest.py` past that size ([ticket 31](../../.scratch/harvester-v2/issues/31-crawl-discovery.md)); [ADR 0001](../adr/0001-package-seams.md#module-map-flat) names the next candidate; the current modules are listed as [architecture](architecture.md#module-map) says. A subpackage's `__init__.py` re-exports its seam, so its callers import from the subpackage, not from its modules.
- **Seams & Dependency Injection**:
  - Network and process I/O (HTTP, the headless browser, external converters) sits behind `typing.Protocol` ports. The ports that exist are listed in [architecture](architecture.md#ports).
  - The filesystem and the clock have no port ([ADR 0001](../adr/0001-package-seams.md#ports)): filesystem code is tested with `tmp_path`, and `sleep` and `monotonic` are passed in as functions (`polite.Clock` carries both).
  - Third-party clients stay behind their port: `httpx` is imported only by `webharvest.fetch`, which implements the `Fetcher` port. ruff `TID251` bans it elsewhere in `src/` (`ruff.toml`).
  - HTML is parsed only by `webharvest.dom.parse`, which keeps one lxml parser per thread (a parser shared between threads corrupts lxml, [ticket 17](../../.scratch/harvester-v2/issues/17-bench-lxml-thread-crash.md)). ruff `TID251` bans lxml's parsers and parse functions elsewhere in `src/` (`ruff.toml`). bs4 parses with `"html.parser"` only.
  - **Build what varies at a composition root** (`cli.py`, the benchmark, the tests): every adapter over the network or a process, which a caller chooses or replaces with a fake. ruff `TID251` bans importing `HttpxFetcher` and `ChromeRenderer` elsewhere in `src/`; `cli.py` imports them with a `noqa` on that line (`ruff.toml`).
  - **A module may build what it alone determines**: objects over the filesystem, or composed of ports it was given, such as `harvest` building `OutputDir` from the request's `out_dir`. A module never builds an adapter over a third-party client.
- **Plain data**: use frozen `dataclasses` for settings and domain values.
- **Configuration**: no configuration file. The precedence is flag > `WEBHARVEST_*` environment variable > default, resolved into a frozen `Settings` in `config.py` from the values `cli.py` passes in, and documented in each harvest command's `--help`. A file (`~/.config/webharvest/config.toml`, read with `tomllib`) is only justified by credentials or per-host profiles; secrets then come from a `*_cmd` command, never from flags.
- **Dev tools outside the wheel**: `bench/` and `corpus/` import `webharvest` so they measure the real package. Their dependencies are in the `bench` dependency group.

## Logging

- Library modules use `logger = logging.getLogger(__name__)` and never print.
- `cli.py` attaches the only handler: stderr, formatted `webharvest: <level>: <message>`, level set by `--log-level` or `WEBHARVEST_LOG_LEVEL` (default `warning`).
- **Logs are not diagnostics.** Per-page diagnostics (HTTP status, WAF, JS-rendered content, extraction loss) are output data; logs debug webharvest itself (a harvest command's `--help` says what else they show).

## Error Handling

- **Catch Specific Exceptions**: Catch precise exception types; never use bare `except:` or swallow unexpected errors.
- **Translate at the adapter boundary**: an adapter turns low-level exceptions into its own typed errors with a user-ready message (`raise … from None` when the cause adds nothing).
- **The CLI catches only known types** and maps them to an `ExitCode`. Anything else is a bug: the CLI prints its traceback to stderr and exits `ANOMALY`, which the output contract gives internal errors, instead of Python's 1, which an agent would read as `BUSINESS_ERROR`.
- **Resource Management**: ALWAYS use context managers (`with` statements) for file handles, connections, and external resources.

## Design & Testing

- **Function Design**: Keep functions focused on a single responsibility with consistent levels of abstraction. Use guard clauses to reduce nesting.
- **Class Design**: Prefer composition over inheritance. Avoid primitive obsession for long-lived domain concepts.
- **Testing**:
  - Write pytest tests for all new functions and domain logic following the Arrange-Act-Assert pattern.
  - Prefer in-memory fakes (`tests/fakes.py`) over real I/O for unit tests.
  - Maintain the configured coverage threshold. See [testing](testing.md).
