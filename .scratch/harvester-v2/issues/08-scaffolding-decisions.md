# Package scaffolding decisions

Type: grilling
Status: open
Blocked by: 01
Label: wayfinder:grilling

## Question

Where redmine-cli and sigd-controlplane diverge, which convention does `webharvest` take? Walk `../research/01-cli-conventions.md` "Decisions for the human" (all except #4–#6, which belong to [Output contract](04-output-contract.md)): CLI library (argparse vs Typer), package layout (flat vs layered), minimum Python (3.12 vs 3.14 — check extractor library support), config (none + `WEBHARVEST_*` env vs file), version source, test tiers (+ opt-in `network` tier) & coverage threshold, `ty` in lint, dev deps, docs shape (AGENTS.md + README), commit style, scaffolding method (copy from redmine-cli vs Copier template), distribution (`git+https` vs `git+ssh`, remote/visibility), HTTP client (stdlib vs `httpx` behind a Protocol), logging & verbosity flag. Output: a short decision list that the scaffolding implementation slice can follow mechanically.
