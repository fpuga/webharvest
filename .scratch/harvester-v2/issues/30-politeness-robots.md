# Politeness and robots

Type: task (AFK)
Status: open
Blocked by: 24, 20
Label: wayfinder:task

## Question

Add per-host politeness and `robots.txt`.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Access options](20-access-options.md) (the values); [Output contract](04-output-contract.md) (`robots_disallowed`, `http_error` with `Retry-After`).

Scope:

- `PoliteFetcher(inner, min_interval, sleep, monotonic)` in `fetch.py`; pages, images and robots go through it. Retries on 429/503, if ticket 20 wants them, as part of it or another `Fetcher` wrapper.
- `robots.py`: `Robots(fetcher).allows(url)`, cached per host, `urllib.robotparser`; `robots_disallowed` as `skipped`.
- The options ticket 20 decides, wired in `cli.py` and `HarvestRequest`.
- Tests: `FakeClock` (`sleep` advances `monotonic`).
