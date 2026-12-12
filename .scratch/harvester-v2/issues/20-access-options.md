# Access options: user agent, rate limit, timeouts

Type: grilling
Status: open
Blocked by: 04
Label: wayfinder:grilling

## Question

> Split out of [Output contract of the webharvest CLI](04-output-contract.md) on 2026-12-12. 04 fixed the diagnostics these options feed (`connect_timeout`, `read_timeout`, `http_error` with `Retry-After` in `detail`, `challenge`, `robots_disallowed`) and the rule that every option that can come from the environment has a `WEBHARVEST_<OPTION>` variable (`docs/contributors/cli.md`).

Which access knobs does the CLI expose, and how? User agent (the map fixes "normal browser User-Agent"), per-host rate limit, connect/read timeouts (today `--connect-timeout`/`--max-time`), the render timeout, the separate polite limit towards `archive.org` for `--wayback`, and retries on 429/503 (honour `Retry-After`? how many?). For each: flag, environment variable only, or fixed; default value; whether it belongs on both `page` and `crawl`.
