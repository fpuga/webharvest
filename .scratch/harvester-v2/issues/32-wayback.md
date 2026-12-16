# Wayback

Type: task (AFK)
Status: open
Blocked by: 30
Label: wayfinder:task

## Question

Add the opt-in Wayback Machine fallback.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) "Wayback"; [Access options](20-access-options.md) (archive.org's rate limit).

Scope:

- `wayback.py`: `Wayback(fetcher).capture(url) -> Capture(wayback_url, captured_at, response)`, `WaybackUnavailable(detail)`; its own `PoliteFetcher` instance towards archive.org.
- `harvest`: applied to every URL that would end `failed` and to `robots_disallowed`; `[original, wayback]` or `[original, wayback_unavailable]`; `wayback_url` and `captured_at` in the frontmatter; discovery never follows links from captures.
- `cli.py`: `--wayback`, `WEBHARVEST_WAYBACK`.
- Tests with `FakeFetcher`; latest capture only (choosing a date is fog).
