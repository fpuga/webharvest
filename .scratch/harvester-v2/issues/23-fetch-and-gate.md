# Fetch layer and gate

Type: task (AFK)
Status: open
Blocked by: 12
Label: wayfinder:task

## Question

Build the `Fetcher` port with precise network diagnostics, and the status/challenge gate.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) (diagnostic codes, `http_error`, `challenge`); `corpus/capture.py` (error→kind mapping); [Build the benchmark corpus](03-build-corpus.md) (AWS WAF 202, Cloudflare 403).

Scope:

- `fetch.py`: `Response(url, final_url, status, headers, body)`, `Fetcher` Protocol, `FetchError(diagnostic)`, `HttpxFetcher`, the only module that imports httpx. 4xx/5xx are a `Response`. `dns_error`, `connect_timeout`, `read_timeout`, `connection_error` and `tls_error` are raised, lifting `capture.py`'s mapping. User agent and timeouts are constants until [ticket 20](20-access-options.md).
- `gate.py`: `gate(response) -> tuple[Diagnostic, ...]`: `http_error` (reason and `Retry-After` in `detail`), `challenge` (vendor by headers: `x-amzn-waf-action`, `cf-mitigated`; vendor in `detail`), `unsupported_content_type` (PDF → "PDF, not processed").
- Tests: `FakeFetcher` in `tests/fakes.py` exposed as a fixture (an unprogrammed URL fails the test; `site(…)` answers 404 for `robots.txt`/`sitemap.xml`); `html_response` and `challenge_response` in `tests/helpers.py`; `HttpxFetcher` in `integration` with `pytest-httpserver` (new dev dependency) plus a raw-socket helper for `connection_error` and `connect_timeout`; `dns_error` with a `.invalid` host.
- Update `docs/contributors/testing.md` (integration tier, network tests paragraph, fakes as fixtures, `monkeypatch`/`pytest-mock` only for what is not a port) in the same commit.
