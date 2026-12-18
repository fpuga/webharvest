# Politeness and robots

Type: task (AFK)
Status: resolved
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

## Answer

Resolved on 2026-12-18, AFK, test-first (`/tdd`), with the values of [Access options](20-access-options.md) and this ticket's Comment unchanged; they are constants in the code, out of `--help`.

- `fetch.py`: `HttpxFetcher` streams the body under the total deadline; `Response.retried_after`.
- `polite.py` (new): `PoliteFetcher(inner, min_interval, sleep, monotonic)` with `honour_crawl_delay`, the retry, and `Clock`.
- `robots.py` (new): `Robots(fetcher).allows(url) -> Permission(refusal, crawl_delay)`.
- `gate.py`: `challenge(response)` public, for the retry; the `; retried once after N s` suffix.
- `harvest(request, *, fetcher, renderer, clock)` builds both; `cli.py` passes `time.sleep` and `time.monotonic`.
- Owners updated: `page --help` (`robots_disallowed`, `read_timeout`, the retry and `robots.txt` failures, what `info` logs show), the skill, `docs/contributors/` (architecture, the clock in the guidelines and in testing).

### Implementation choices this ticket left open (accepted by the human, 2026-12-18)

1. **`PoliteFetcher` lives in `polite.py`, not `fetch.py`** (this ticket's Scope, 20's Owner column). The retry must use the gate's challenge rule, and `gate.py` imports `fetch.Response`, so `fetch.py` cannot import the gate; `fetch.py` also already held four things. Only `DEADLINE_S` is in `fetch.py`.
2. **`harvest` builds the `PoliteFetcher` and `Robots`**, from the `Fetcher` it receives (a module "may build what it alone determines … composed of ports it was given"), and takes the clock as `clock: Clock`, a frozen dataclass of the two functions, not a Protocol: ruff's `PLR0913` refused a fifth parameter. That way `harvest` hands `Robots`' `Crawl-delay` to the `PoliteFetcher` and can make 29's render wait its turn, and `harvest`'s tests keep the plain `FakeFetcher`.
3. **`robots.txt` statuses follow RFC 9309 §2.3.1**, not `RobotFileParser.read()` (which disallows on 401/403): any 4xx allows everything; a 5xx, after the retry rule, disallows the whole site: `robots_disallowed`, detail `<robots url> answered 503 Service Unavailable, which disallows the whole site until it answers` (the skill calls it transient); a fetch without a response fails every page of that site with the same code, detail `robots.txt: <detail>`, without fetching them, kept for the harvest. Reporting the network code instead of `robots_disallowed` keeps a `dns_error` a `dns_error`.
4. **Product token `webharvest`** for `User-agent` matching; `*` groups apply too. The requests still send the browser user agent.
5. **A `Retry-After` date counts from the response's `Date`** (the server's clock), else from webharvest's; "a past date retries at once" still waits for the host's 1 s interval.
6. **"Retried once" also on other failures of the retry**: a `challenge` on the second attempt, and a `FetchError` (the suffix appended to its detail).
7. **Images are not checked against `robots.txt`**, only spaced; robots governs the pages webharvest is asked for.

### Known limits (checked by reading `urllib/robotparser.py` of CPython 3.14.2, 2026-12-18)

- The first matching rule wins, not the longest (RFC 9309): `Disallow: /a` before `Allow: /a/b` disallows `/a/b`. No `*` or `$` inside a path (only a whole path of `*`). `Crawl-delay` only in whole seconds (`isdigit()`), so `0.5` or `2.5` is ignored. `Request-rate` is not used.
- Redirect hops happen inside one `HttpxFetcher.fetch`: the robots of a redirect's target host are not read, and its hops are not spaced.
- The deadline is checked per chunk of the body, as decided: a slow redirect chain or slow headers are caught only when the body starts, and an empty body is not checked.
- Revisit triggers: a real run disallowed by a longest-match or wildcard rule webharvest misread; a fractional `Crawl-delay` that mattered.

### Live runs (2026-12-18)

- `webharvest page --log-level info "https://news.ycombinator.com/item?id=1" https://news.ycombinator.com/newsguidelines.html https://news.ycombinator.com/login`, whose `robots.txt` (read with `curl` first) has `User-Agent: *`, `Crawl-delay: 30` and `Disallow: /login`: two `info: waiting 9.4 s for news.ycombinator.com` (the cap of 10 s, start to start, each response ~0.6 s), the two pages harvested clean, `/login` skipped with `robots_disallowed` (`disallowed by https://news.ycombinator.com/robots.txt`) and never requested, exit 3, 20.8 s in all.
- `docs.astral.sh` (`robots.txt` 404) with two pages: `waiting 0.9 s` twice, both harvested, exit 0.
- Not observed live: the retry (no server could be made to answer 429/503 on demand) and the deadline; both are tested against fakes and a local server only.
- `bench verify` not run: neither `bench/` nor `corpus/` uses `fetch`, `gate` or `harvest` (`capture.py` imports only the unchanged headers).

### Code review (2026-12-18)

`/code-review` against `24d2cf6`, Standards and Spec axes; the fixes were folded into this ticket's commit at the human's request. Fixed:

- **A challenge on `robots.txt`**, whatever its status, is a `robots.txt` that could not be read: every page of that site fails with `challenge`, detail `robots.txt: <vendor>`, unfetched, like a fetch without a response. Before, a 503 challenge was reported as a transient `robots_disallowed` (choice 3 did not cover it) and a 403 one allowed everything. `page --help` says so.
- **"Retried once after N s"**: N is now the wait the retry actually had, in whole seconds (a past date says 1 s, a `Crawl-delay` above the `Retry-After` says the `Crawl-delay`), not the unrounded `Retry-After` (`6.94456 s`). `Response.retried_after` holds that wait.
- **Two sites on one host** (another port or scheme): the longest `Crawl-delay` wins instead of the last one handed over.
- Structure: `Diagnostic.after_retry` writes the suffix in one place (it was built in four); the reason phrase is `Response.reason_phrase`; `gate.py` keeps only the gate. `Robots` keeps each unreadable site's diagnostic and raises a fresh `FetchError` per page.
- Docs: `architecture.md`'s module map says what each module is for instead of listing its names, which went stale in this commit; `PoliteFetcher` is in the Ports table; `--help` and the skill say waits are per host.

Not changed: `PoliteFetcher` keeps the Scope's signature instead of taking a `Clock`; `Permission.allowed` stays (used only in tests); `harvest` still hands the `Crawl-delay` from `Robots` to the `PoliteFetcher`, as choice 2 decided. No `BREAKING CHANGE:` footer: the human decided none is needed for now.

## Comments

**2026-12-18, from [Access options](20-access-options.md).** Its Answer is the spec; in short, **no flag or variable**: nothing to wire in `cli.py` or `HarvestRequest`, and `--help` does not change (20, decision 1). Constants in `fetch.py`:

- **Total deadline, 60 s per fetch** (connect, redirects and the whole body): `HttpxFetcher` streams the body and checks a monotonic clock per chunk; on expiry `read_timeout` with `response not complete within 60 s`. For every fetch: pages, images, `robots.txt`, archive.org.
- **One retry** on 429/503 only with `Retry-After` of 60 s or less (seconds or an HTTP date; a past date retries at once); the wait holds back the whole host; never a challenge (the gate's rule, whatever the status), a network error or a timeout; a failed retry's detail ends `; retried once after N s`.
- **`PoliteFetcher`**: 1 s between the starts of two requests to one host, any kind; `Crawl-delay` above 1 s honoured up to 10 s (`Robots` has to hand it over); each wait logged at `info` (`waiting 4.0 s for example.com`). The render's navigation goes through the same per-host clock ([29](29-render-escalation.md)).
- No body-size limit (20, decision 4).
