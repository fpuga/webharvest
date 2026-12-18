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

## Comments

**2026-12-18, from [Access options](20-access-options.md).** Its Answer is the spec; in short, **no flag or variable**: nothing to wire in `cli.py` or `HarvestRequest`, and `--help` does not change (20, decision 1). Constants in `fetch.py`:

- **Total deadline, 60 s per fetch** (connect, redirects and the whole body): `HttpxFetcher` streams the body and checks a monotonic clock per chunk; on expiry `read_timeout` with `response not complete within 60 s`. For every fetch: pages, images, `robots.txt`, archive.org.
- **One retry** on 429/503 only with `Retry-After` of 60 s or less (seconds or an HTTP date; a past date retries at once); the wait holds back the whole host; never a challenge (the gate's rule, whatever the status), a network error or a timeout; a failed retry's detail ends `; retried once after N s`.
- **`PoliteFetcher`**: 1 s between the starts of two requests to one host, any kind; `Crawl-delay` above 1 s honoured up to 10 s (`Robots` has to hand it over); each wait logged at `info` (`waiting 4.0 s for example.com`). The render's navigation goes through the same per-host clock ([29](29-render-escalation.md)).
- No body-size limit (20, decision 4).
