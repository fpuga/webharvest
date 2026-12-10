# CLI conventions from the user's existing CLIs

Type: research
Status: resolved
Blocked by: —
Label: wayfinder:research

## Question

How does the user like to build Python CLIs? Inspect `/home/fpuga/development/readi/redmine-cli` and `/home/fpuga/development/try/sigd-controlplane` and extract the conventions `webharvest` should follow: repo/package layout (src-layout, module seams), CLI library and command structure, `pyproject.toml` / `uv` setup and how it is installed (`uv tool install`?), entry points, config & env handling, output format conventions (human vs. `--json`, stdout/stderr split, exit codes), logging, error handling, testing layout and tooling (pytest, fixtures, network mocking), linting/formatting/pre-commit, docs (README, AGENTS.md / CLAUDE.md), and anything that differs between the two repos (flag as a decision for the human).

## Findings

Both repos share one tooling lineage: Copier template → sigd-controlplane → redmine-cli, which says it was "adapted from sigd-controlplane". The shared conventions are a src layout built with `uv_build` and installed with `uv tool install git+…`, a committed `uv.lock`, a 7-day `exclude-newer` cooldown, and pytest configured in `pytest.ini` with one tier marker per file and a coverage gate in `scripts/test.sh`. Both use ruff with `select = ["ALL"]` and strict complexity limits, run everything through prek, and keep `scripts/{install,test,lint,format,clean}.sh`, with no Makefile. The CLI layer is thin: pure render and domain code, I/O behind Protocols, named exit codes, results on stdout, and errors on stderr as `prog: error: …`.
The repos differ on the CLI library (argparse vs Typer), the package layout (flat vs layered/hexagonal), the minimum Python (3.12 vs 3.14), exit code 3 for warnings, `--output-mode json`, the config file format (INI vs YAML), the version source, the test tiers and coverage threshold (85 vs 90), AGENTS.md, and commit style. All 20 decisions, each with a recommendation, are listed in the research doc. Watch out for two things: `clean.sh --all` deletes `.cache/`, where the map planned to keep corpus snapshots, and SC's hardcoded `__version__` has drifted from its `pyproject.toml`.
Full report: [../research/01-cli-conventions.md](../research/01-cli-conventions.md)

## Answer

Adopt the shared lineage conventions (Copier template → sigd-controlplane → redmine-cli; redmine-cli is the leanest, newest instance): src-layout + `uv_build`, `uv tool install git+…`, committed `uv.lock`, `exclude-newer = "7 days"`, pytest via `pytest.ini` with one tier marker per file + coverage gate in `scripts/test.sh`, ruff `select = ["ALL"]`, prek hooks, `scripts/{install,test,lint,format,clean}.sh`, thin CLI over pure code with I/O behind Protocols, named exit codes, stdout results / stderr `prog: error: …`, agent-facing `--help`, full output to disk + capped stdout summary, local `ThreadingHTTPServer` for HTTP tests. The 20 points where the two repos differ are human decisions: output/exit-code ones (4, 5, 6) go to [Output contract](04-output-contract.md); the rest to [Package scaffolding decisions](08-scaffolding-decisions.md). Gotcha: `scripts/clean.sh --all` wipes `.cache/` — flagged on [Build the benchmark corpus](03-build-corpus.md).
