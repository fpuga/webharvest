# CLI conventions from the user's existing CLIs

Type: research
Status: claimed
Blocked by: —
Label: wayfinder:research

## Question

How does the user like to build Python CLIs? Inspect `/home/fpuga/development/readi/redmine-cli` and `/home/fpuga/development/try/sigd-controlplane` and extract the conventions `webharvest` should follow: repo/package layout (src-layout, module seams), CLI library and command structure, `pyproject.toml` / `uv` setup and how it is installed (`uv tool install`?), entry points, config & env handling, output format conventions (human vs. `--json`, stdout/stderr split, exit codes), logging, error handling, testing layout and tooling (pytest, fixtures, network mocking), linting/formatting/pre-commit, docs (README, AGENTS.md / CLAUDE.md), and anything that differs between the two repos (flag as a decision for the human).
