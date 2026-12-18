# Access options: user agent, rate limit, timeouts

Type: grilling
Status: resolved
Blocked by: 04
Label: wayfinder:grilling

## Question

> Split out of [Output contract of the webharvest CLI](04-output-contract.md) on 2026-12-12. 04 fixed the diagnostics these options feed (`connect_timeout`, `read_timeout`, `http_error` with `Retry-After` in `detail`, `challenge`, `robots_disallowed`) and the rule that every option that can come from the environment has a `WEBHARVEST_<OPTION>` variable (`docs/contributors/cli.md`).

Which access knobs does the CLI expose, and how? User agent (the map fixes "normal browser User-Agent"), per-host rate limit, connect/read timeouts (today `--connect-timeout`/`--max-time`), the render timeout, the separate polite limit towards `archive.org` for `--wayback`, and retries on 429/503 (honour `Retry-After`? how many?). For each: flag, environment variable only, or fixed; default value; whether it belongs on both `page` and `crawl`.

## Answer

Resolved on 2026-12-18 in a grilling session with the human. Nothing was implemented: [Politeness and robots](30-politeness-robots.md) builds the fetch side, [Render and escalation](29-render-escalation.md) the render timeout, [Wayback](32-wayback.md) archive.org's limit (dated Comments on each). No ADR: every value is a constant in the code, reversible without a contract change. The human found `--help` growing too large; that opened [Progressive disclosure for `--help`](42-help-progressive-disclosure.md), and decision 1 applies its idea here already.

### Facts checked (2026-12-18)

- **No access knob today.** `webharvest page --help` (0.1.0) has none. `--connect-timeout` and `--max-time` were the curl options of `database-diff-tools/scripts/harvest_web.py` (lines 215–225: `CONNECT_TIMEOUT_S = 10`, `MAX_TIME_S = 30`, curl's total per request). It had no delay between requests (no `sleep` in the script).
- **`src/webharvest/fetch.py`** fixes `USER_AGENT` (desktop Chrome 158), `CONNECT_TIMEOUT_S = 10.0` and `READ_TIMEOUT_S = 30.0`; `HttpxFetcher` reads the whole body (`response.content`) before the gate. `corpus/capture.py` imports `BROWSER_HEADERS`/`USER_AGENT`, waits 5 s per host and 2 s towards archive.org, and renders with Playwright, `wait_until="networkidle"`, 45 s.
- **httpx 0.29.0 has no total timeout**: `httpx.Timeout` has `connect`, `read`, `write` and `pool` only (`inspect.signature`), and `read` bounds each wait for data. A server that drips bytes is never cut off.
- **`Retry-After`** is either `delay-seconds` or an `HTTP-date` (RFC 9110 §10.2.3). The gate already copies it into `http_error`'s `detail`.
- **archive.org publishes no limit.** The `wayback` library's release notes (v0.5.1, 2026-06-19) lowered its default CDX search rate to 24 requests/minute "to match the actual hard limits now set on Wayback Machine servers"; its memento default (8/s) comes from a model summary of its usage page, **(unverified)**. Internet Watch (2026-09-17) reported months of floods, many 429s and legitimate users blocked by mistake.
- **No friction-log entry about timeouts** in `database-diff-tools/meta/friction-log.md` (the two `timeout` hits are URL slugs).
- **`urllib.robotparser`** reads `Crawl-delay` (`crawl_delay()`); it is not part of RFC 9309.

### Decisions

1. **No new flag or `WEBHARVEST_*` variable; the values stay out of `--help`.** Each value below is a constant in the module that uses it. It reaches the agent in a diagnostic's `detail` when it matters (`no data from the server for 30 s`), or in an `info` log; `--help` would only gain what an agent needs before running, and nothing here qualifies. Every value applies to `page` and `crawl` alike. Revisit trigger for any knob: a real run that a different value would have saved.

| Knob | Value | Owner | Reasons |
| --- | --- | --- | --- |
| User agent | Desktop Chrome, as today; `ChromeRenderer` sends the same one, not `HeadlessChrome` | `fetch.USER_AGENT` | The map fixes a normal browser UA; the corpus is captured with it, so the bench measures what the CLI sees. An override only serves to pose as another browser past a block (close to evasion) or to announce a bot (more blocks). Bumping it is a code change plus a corpus recapture. |
| Connect timeout | 10 s, as today | `fetch.py` | No real case asked for more. |
| Per-read timeout | 30 s, as today | `fetch.py` | Same. |
| Total deadline per fetch | 60 s: connect, redirects and the whole body; `HttpxFetcher` streams the body and checks a monotonic clock per chunk | `fetch.py` | Pages run one at a time, so a dripping server or a huge file would freeze the harvest. Twice `harvest_web.py`'s total, which nobody complained of; about 60 MB at 1 MB/s. Applies to every fetch: pages, images, `robots.txt`, archive.org. |
| Retries | At most one, only on 429/503 **with** `Retry-After` of 60 s or less (seconds, or a date turned into seconds from now; a past date retries at once). The wait holds back every request to that host. Never a challenge, whatever its status; never a network error or a timeout. | `fetch.py` (30) | A 503 without `Retry-After` is usually an outage, a 429 without it gives no figure to respect. Longer waits are the agent's call (later, or `--wayback`). Retrying a challenge is close to evasion. Retrying a timeout would double the deadline. |
| Per-host interval | 1 s between the starts of two requests to one host, any kind (page, image, `robots.txt`, a render's navigation). `Crawl-delay` above 1 s is honoured up to 10 s. Waits logged at `info` (`waiting 4.0 s for example.com`). | `fetch.py` (30) | No burst, and `--download-images` stays bearable: Altova's 424-image page is 7 min at 1 s, 35 min at `capture.py`'s 5 s. A larger `Crawl-delay` (60 s) would make a 40-page crawl look like a hang. |
| archive.org | 3 s between the starts of two requests to any `*.archive.org` host, one budget for the lookup and the `id_` capture; the retry rule applies, its wait holding back all of archive.org | `wayback.py` (32) | Under the strictest known limit (24/min) with margin, the human's choice for more respect (20/min), without guessing which endpoint counts against which. About 6 s per page that falls back. |
| Render timeout | 45 s from navigation to the DOM taken; Chrome's start-up not counted; on expiry `render_error` (04), its `detail` carrying the number. Subresources are not throttled. | `render.py` (29) | `capture.py`'s value: its 6 rendered snapshots all ended on `networkidle` within it (`corpus/snapshots/*/meta.json`, checked 2026-12-18). |

2. **The total deadline is a `read_timeout`** with its own detail, `response not complete within 60 s`, against today's `no data from the server for 30 s`. No new code: the list is closed and the detail says which limit tripped.
3. **A failed retry says so**: `Too Many Requests; Retry-After: 20; retried once after 20 s`.
4. **No body-size limit.** The deadline bounds every download. Stopping early on a declared `Content-Type` would need a per-call parameter on the `Fetcher` that also downloads images, and the gate sniffs `%PDF-` when the header lies; a size cap would need a diagnostic the closed list lacks. **Trigger**: a real run where large non-HTML downloads cost noticeable time or memory; then a separate `Fetcher` method for the early stop, or a cap with a contract change.
5. **For 29, not decided here:** with `networkidle`, a page that never goes quiet (analytics, long-polling) would reach 45 s and end in `render_error` with its content already loaded. Weigh it when choosing the wait condition; 04's `render_error` on a wait timeout is not reopened.

Sources: [wayback release history](https://wayback.readthedocs.io/en/latest/release-history.html), [wayback usage](https://wayback.readthedocs.io/en/latest/usage.html), [Internet Watch, 2026-09-17](https://internet.watch.impress.co.jp/docs/yajiuma/2141663.html), [RFC 9110 §10.2.3](https://www.rfc-editor.org/rfc/rfc9110#section-10.2.3).
