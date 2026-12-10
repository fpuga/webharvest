# Build the benchmark corpus

Type: task (AFK)
Status: open
Blocked by: —
Label: wayfinder:task

## Question

Assemble the benchmark corpus so extractors can be scored. From `database-diff-tools/meta/friction-log.md`, `wiki/log.md`, `wiki/rejected.md`, `sources/*.md` and `git log` of that repo, list every URL that caused harvesting trouble and, per URL, the concrete expected content (must-contain strings/structures, must-not-contain artefacts, expected metadata, expected discovery results such as "seed X must discover ≥ N pages incl. Y", or expected diagnostic such as "HTTP 404" / "DNS failure" / "Cloudflare challenge"). Decide and document the manifest format (e.g. `corpus/manifest.yaml`), capture full HTML snapshots into a gitignored snapshot dir (NOT plain `.cache/`: the adopted `scripts/clean.sh --all` convention wipes `.cache/` — pick e.g. `corpus/snapshots/` gitignored, or exclude it from `clean.sh`; see [CLI conventions](01-cli-conventions.md)) with capture date and Wayback URL when available, and record which cases are no longer reproducible (site changed/dead). For JS-rendered cases a plain HTML snapshot cannot reproduce the headless path: also record a **HAR** (own small Playwright script with `channel="chrome"`, replayable offline via `route_from_har`; gitignored like the snapshots) — see [Simon Willison tooling](09-simonw-tooling-relevance.md). Include at least one strict-CSP page if one exists among the cases. Add a few **control** pages trafilatura already handles well, so regressions are visible too.
