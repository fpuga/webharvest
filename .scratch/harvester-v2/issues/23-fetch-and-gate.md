# Fetch layer and gate

Type: task (AFK)
Status: resolved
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

## Answer

Resolved on 2026-12-16, AFK, test-first through the public interfaces (`/tdd`), then reviewed twice with `/code-review` (standards and spec axes) and fixed. Nothing in a `## Answer` or in ADR 0001 was reopened; the choices the ticket left open are listed below with the reason for each. Versions: httpx 0.29.0, httpcore 1.0.9, pytest-httpserver 1.2.1, werkzeug 3.1.9, ruff 0.17.6 (`uv.lock`).

### What the package has now

- **`fetch.py`**:
  - `Response(url, final_url, status, headers, body)`: `url` is the requested URL, `final_url` the one that answered after redirects. `headers` has lower-case names, with a repeated header's values joined by `, ` (httpx's `Headers.items`, read in 0.29.0 and checked with `Set-Cookie`). `body` holds the raw bytes. `media_type` is the `Content-Type` without its parameters, in lower case, or `""` without one.
  - The `Fetcher` Protocol (`fetch(url) -> Response`) and `FetchError(diagnostic)`.
  - `HttpxFetcher`, a context manager that opens one `httpx.Client` on entering and closes it on leaving; a fetch outside its `with` block raises `RuntimeError`. It follows redirects, sends `BROWSER_HEADERS` (a desktop-Chrome `USER_AGENT` plus browser `Accept` and `Accept-Language`) and uses `CONNECT_TIMEOUT_S` = 10 and `READ_TIMEOUT_S` = 30, all module constants until ticket 20.
  - Any 4xx/5xx is a `Response`. Every `httpx.HTTPError` becomes a `FetchError`:

    | httpx error                                                                        | Code               | `detail`                                         |
    | ---------------------------------------------------------------------------------- | ------------------ | ------------------------------------------------ |
    | `ConnectTimeout`                                                                   | `connect_timeout`  | `no connection within 10 s`                      |
    | any other `TimeoutException`                                                       | `read_timeout`     | `no data from the server for 30 s`               |
    | low-level error is a `socket.gaierror`                                             | `dns_error`        | the resolver's text (`[Errno -2] Name or service not known`) |
    | low-level error is an `ssl.SSLError`                                               | `tls_error`        | OpenSSL's text (`[SSL: CERTIFICATE_VERIFY_FAILED] … certificate has expired …`) |
    | anything else (refused, reset, hang-up, redirect loop, unsupported scheme, bad gzip) | `connection_error` | the low-level error's text                       |

- **`gate.py`**: `gate(response) -> tuple[Diagnostic, ...]`, pure. It returns at most one diagnostic, from the first rule that applies:
  1. `challenge` when `x-amzn-waf-action` (AWS WAF) or `cf-mitigated` (Cloudflare) is present, whatever the status, with `detail` like `AWS WAF (x-amzn-waf-action: challenge)`;
  2. `http_error` for status ≥ 400, with `detail` the standard reason phrase plus `; Retry-After: <value>` when the header is present (`Too Many Requests; Retry-After: 120`), or `non-standard status` (Cloudflare's 520);
  3. `unsupported_content_type` with `PDF, not processed` when the type is `application/pdf` or the body starts with `%PDF-`, and `<media type>, not processed` for any other type that is neither `text/html` nor `application/xhtml+xml`.
- **Dependencies**: `httpx` moved from the `bench` group to `[project] dependencies` at the same version. `pytest-httpserver==1.2.1` is a new `dev` dependency. No version in `uv.lock` moved (see Verification).
- **Lint**: ruff `TID251` bans `httpx` in `src/` except `fetch.py` (`ruff.toml`).
- **Tests**:
  - `tests/test_gate.py` (unit, 20 tests).
  - `tests/test_fetch.py` (integration, 13 tests, `HttpxFetcher` against `pytest-httpserver` and raw sockets).
  - `tests/test_fakes.py` (unit, 5 tests).
  - `FakeFetcher` in `tests/fakes.py`, with a `fake_fetcher` fixture.
  - `http_response`, `html_response`, `challenge_response`, `hanging_up_server`, `closed_port_url` and `unanswered_connect_server` in `tests/helpers.py`.

### Choices the ticket left open

1. **Classified by the low-level error's type, not by its text.** `capture.py` matches four resolver messages; `fetch.py` checks whether the error under httpx's is a `socket.gaierror` (DNS) or an `ssl.SSLError` (TLS). That covers every resolver failure (including `EAI_AGAIN` offline) and every certificate failure without a list of texts. The walk follows `__context__` as well as `__cause__`: httpcore 1.0.9's pool re-raises with `raise exc from None`, which keeps the `gaierror` only as context (found when a stricter walk broke the DNS and TLS tests; see Verification).
2. **`connection_error` is the catch-all.** The contract's list is closed and the human asked for no new codes. So every failure without a response that is neither a timeout, DNS nor TLS is a `connection_error`, and its `detail` says which. That covers a refused connection, a reset, a server that hangs up, a redirect loop (`Exceeded maximum allowed redirects.`), an unsupported scheme and a body that does not decode. `capture.py` called the same set `connect_error`/`network_error`.
3. **Every timeout that is not a connect is a `read_timeout`.** A GET has no body to time out writing, and one fetch at a time never waits for the pool. The `detail` gives the limit, because httpx's own text is only `timed out`.
4. **Timeouts are per read, not per page.** httpx's read timeout bounds each wait for data, unlike curl's `--max-time` in `harvest_web.py`, so a server that drips bytes is not cut off. Ticket 20 decides whether a total limit is needed. The values are `capture.py`'s, and `harvest_web.py`'s connect timeout: 10 s connect, 30 s read.
5. **`HttpxFetcher` takes `connect_timeout` and `read_timeout` keyword arguments**, defaulting to the constants. The tests shorten them (0.1–0.2 s), and the CLI will not pass them. This is the ADR's "inject what the tests need" applied to a value, not a new knob.
6. **`HttpxFetcher` owns its client and is a context manager.** `cli.py` cannot build an `httpx.Client` without importing httpx, and a client per fetch would lose connection reuse inside a site. The client is opened on entering, not in `__init__`, so a caller that forgets the `with` fails at once instead of leaking a client (second review).
7. **The gate returns at most one diagnostic**, in the order challenge → error status → content type. A Cloudflare 403 challenge is a `challenge` only, not also an `http_error`: 04 says "`challenge` for every WAF/anti-bot block whatever the status". A 404 PDF is an `http_error`: the status says more than the type. A failed page with several diagnostics comes from several attempts (04), which `harvest` adds.
8. **A challenge is recognised by the presence of its header**, whatever the value (AWS WAF sends `challenge` or `captcha`), and `detail` names the vendor and the header with its value. A page merely served by Cloudflare or CloudFront (`server`, `cf-ray`) is not a challenge (tested).
9. **The reason phrase is the standard one** (`http.HTTPStatus`): HTTP/2 sends none, and `Response` does not carry one.
10. **Only HTML and XHTML are processed.** Every other declared type is skipped as `unsupported_content_type` with the type in `detail`, including `text/plain` and `text/markdown`. Whether webharvest should keep plain-text or Markdown files as they are is a contract question for the human; it is not decided here. A response **without** `Content-Type` is let through, as browsers sniff it: a body that is not HTML ends in `no_content`, unless it starts with `%PDF-`. That signature check exists because S3-style hosts serve PDFs as `application/octet-stream` (raised in review), and the map wants PDFs reported as "PDF, not processed".
11. **`capture.py` does not use `webharvest.fetch` to fetch**, though both map httpx errors. Reasons:
    - `meta.json` records things `Response` does not carry: the redirect chain.
    - The robots and Wayback lookups use the same client.
    - Its `error_kind` is a capture fact with its own documented vocabulary ([ticket 21](21-rename-corpus-diagnostics.md): it "stays a capture fact"; `corpus/README.md`; `bench/corpus.py` reads `connect_timeout`). Switching would rename `timeout`/`connect_error`/`network_error` in every recaptured `meta.json` for no gain to the bench.

    It does import `BROWSER_HEADERS` and `USER_AGENT` from `webharvest.fetch`. A WAF answers by what it sees, so the corpus is captured as webharvest fetches, and a UA bump in webharvest reaches the next capture. The values are byte-identical to the old ones, so the corpus output does not change.
12. **The fakes.**
    - `FakeFetcher.respond(response)` keys by `response.url`, `fail(url, code, detail)` programs a `FetchError`, and `site(root, pages)` serves each path at `urljoin(root, path)`. Its default 404s are `/robots.txt` and `/sitemap.xml` at the host's root, where a crawler asks for them, so a site under a path gives its own with the leading `/` (second review: a relative `robots.txt` landed under the path and left the root's 404 in place). A `str` is served as an HTML page and a `Response` as is, so a test can give `robots.txt` as `text/plain`.
    - An unprogrammed URL calls `pytest.fail`, whose exception is a `BaseException` that no `except Exception` in the code under test can swallow.
    - The fakes' promises are tested in `tests/test_fakes.py`, because later slices' tests rely on them.
    - `http_response(url, body, *, status, headers)` takes the headers as given, for a body that is not HTML or has no `Content-Type`; `html_response(url, html, *, status, headers)` builds on it with `text/html`. Neither has a `final_url` argument (ruff's argument limit; `dataclasses.replace` covers a redirect). `challenge_response(url, "aws-waf" | "cloudflare")` uses the status and headers the corpus recorded (202 + `x-amzn-waf-action: challenge`, 403 + `cf-mitigated: challenge`).
13. **Local failures.**
    - `read_timeout`: a `pytest-httpserver` handler that sleeps 0.5 s against a 0.1 s read timeout.
    - `tls_error`: an `https://` request to the plain-HTTP `httpserver`.
    - `connection_error`: `hanging_up_server` (reads the request and closes) and `closed_port_url` (a port nobody listens on).
    - `connect_timeout`: `unanswered_connect_server`, a listening socket with `backlog=0` and its queue filled. Linux drops the next SYN, so the client waits. The test is skipped outside Linux.
    - `dns_error`: a `.invalid` host.

### Verification

- **Exception chains, probed** (script in the session scratchpad, httpx 0.29.0): `.invalid` host → `httpx.ConnectError` ← `httpcore.ConnectError` ← `socket.gaierror`; `https://` to a plain server → `ssl.SSLError`; refused → `ConnectionRefusedError`; hang-up → `RemoteProtocolError`; silent server → `ReadTimeout`; non-routable `10.255.255.1` → `ConnectTimeout`. A walk that honoured `__suppress_context__`, as a traceback does, made the DNS and TLS tests fail, which is how httpcore's `from None` was found (`httpcore/_sync/connection_pool.py`, lines 256 and 407); the walk was restored.
- **`connect_timeout` locally**: the backlog probe gave `ConnectTimeout` in about 0.33 s, 3 runs out of 3 (Linux 6.14). The fetch and fake tests then passed 20 runs out of 20.
- **Live probes, one request each, not in the suite**:
  - `expired.`, `self-signed.` and `wrong.host.badssl.com` → `tls_error` with `CERTIFICATE_VERIFY_FAILED` and the reason.
  - Corpus URLs through `HttpxFetcher` + `gate`:
    - `quest-toad-product-waf` → 202, `challenge` `AWS WAF (x-amzn-waf-action: challenge)`;
    - `idera-wiki-turnstile` → 403, `challenge` `Cloudflare (cf-mitigated: challenge)`;
    - `idera-sqlcomparison-404` → 404, `http_error` `Not Found`;
    - `pgkit-dns` → `dns_error` `[Errno -2] Name or service not known`;
    - `control-postgresql-pg-dump` → 200, `()`.

    These match ticket 03's recorded diagnostics.
- **ruff `TID251` for httpx: verified.** With `"httpx"` banned, ruff 0.17.6 flagged `import httpx`, `from httpx import Client`, `import httpx as hx`, `from httpx._client import …` and `import httpx._exceptions` (probe in the scratchpad). Configured: a temporary `src/webharvest/_probe_tid.py` was flagged twice, and `fetch.py`, `bench/`, `corpus/` and `tests/` were not. Known limit: ruff's per-file ignores are per rule, not per banned name. So `fetch.py` is also exempt from the lxml bans, and `dom.py` from the httpx ban; a review sees either.
- **`uv.lock`**: the package versions before and after, parsed with `tomllib`, differ only by three additions: `markupsafe` 3.0.4, `pytest-httpserver` 1.2.1 and `werkzeug` 3.1.9. Their uploads are dated 2026-10-02, 2026-11-10 and 2026-09-27, inside `exclude-newer = "7 days"`.
- **`capture.py`**: its imported `USER_AGENT` equals the `user_agent` recorded in the snapshots' `meta.json`. `uv run corpus/capture.py --help` and a kept case (`[keep] control-postgresql-pg-dump`) run. No recapture was needed.
- **`bench verify`** after the first commit: "results.json is up to date" (no bench code changed; the check is for the dependency move).
- `./scripts/lint.sh` and `./scripts/lint.sh --all` are clean. `./scripts/test.sh`: 313 passed, coverage of `src/webharvest` 100 % (317 statements). The gate went from 92 % to 94 % (testing.md, ratcheting).
- **First review** (`/code-review`, two parallel sub-agents). Applied in `e6ec1b8`:
  - the PDF signature;
  - the Linux skip;
  - `try/finally` in `hanging_up_server`;
  - the comment on the constants;
  - the module docstring;
  - `testing.md` linking to the helpers' and fakes' docstrings instead of repeating them, and saying how the `.invalid` rule was verified;
  - `capture.py`'s docstring.

  Not applied, with the reason:
  - `httpx.InvalidURL` is not an `HTTPError`, so it propagates (see 24 and 31 below).
  - `html_response` keeps the ticket's name, though tests also build non-HTML responses with it.
  - `tests/helpers.py` keeps the socket servers: `testing.md` now names them there.

- **Second review** (`/code-review` of the four commits after `da5b8dd`, same two axes). Nothing missing from the Question. Applied in `e6ec1b8` too, by rewriting the commits instead of adding one:
  - the refused-connection test uses the new `closed_port_url` helper instead of its own socket (testing.md: failures below HTTP use the helpers);
  - the `.invalid` comment in `test_fetch.py` says offline is unverified, as `testing.md` does;
  - the new tests annotate their parameters and the `fetcher` fixture its return;
  - `Response.media_type` replaces the gate's `_media_type`, and the gate names `PDF_MEDIA_TYPE`;
  - `http_response` replaces the `Response`s built by hand in `test_gate.py` and the `text/plain` robots built with `html_response`;
  - `HttpxFetcher` opens its client on entering (choice 6);
  - `FakeFetcher.site`'s docstring and test for a root under a path (choice 12);
  - `testing.md` says "`monkeypatch` or `pytest-mock`", as ADR 0001 and 12b do, instead of "`pytest-mock` is not a dependency";
  - the `Response.headers` docstring moved from the docs commit to the code one, and `e6ec1b8` lost the `gate` scope it did not fit.
- After the second review the fetch and fake tests passed 20 runs out of 20 again.

### For later tickets

- **24 (`page`):**
  - Decode `Response.body` before `parse`, with the browser-like rule `bench/corpus.py` already has (`_encoding`: header charset, then a `<meta charset>` prescan, then UTF-8; ticket 14). Moving it into `src/` makes it a stage `harvest` and the bench share.
  - Use `gate` before `parse`. Turn a `FetchError` into a `failed` record with `http_status: null`, and record `Response.status` and `final_url` for gated pages too.
  - `cli.py` builds `HttpxFetcher` in a `with` block.
  - Validate requested URLs (scheme `http`/`https`, a host) before any fetch, exit 2 on a bad one. `HttpxFetcher` reports an unsupported scheme as `connection_error`, and `httpx.InvalidURL` escapes as a traceback.
  - `FakeFetcher`, `html_response` and `challenge_response` are ready.
- **31 (crawl):** discovered URLs must be filtered to `http(s)` and well-formed before they reach the `Fetcher`, for the same reason.
- **29 (render):** `gate` takes a `Response`, but `Rendered` has a status and no headers. Either `ChromeRenderer` exposes the navigation's response headers, so that challenges are recognised in the render too, or `harvest` gates the rendered status only. Chrome's `net::ERR_*` should map to the same codes (04).
- **20 (access options):** decide the UA, the per-read vs total timeout (choice 4), and retries on 429/503 honouring `Retry-After`, which `http_error`'s `detail` already carries. `HttpxFetcher` reads the whole body before the gate, so a large PDF is downloaded only to be skipped; a size limit or a streamed check of `Content-Type` is the fix if that bites.
- **30 (politeness):** `PoliteFetcher(inner, …)` wraps any `Fetcher`. Its tests can use `FakeFetcher.site`, whose `robots.txt` and `sitemap.xml` are 404 unless given.
- **Contract question for the human:** whether `text/plain` and `text/markdown` responses should be harvested as they are instead of skipped (choice 10).

### Changes the ticket did not ask for

- `capture.py` imports `BROWSER_HEADERS` and `USER_AGENT` from `webharvest.fetch` (same values), and its docstring and `corpus/README.md` say so.
- The gate recognises a PDF by its `%PDF-` signature when the type does not say (choice 10, from review).
- Every non-HTML type is skipped, not only PDF, and a response without `Content-Type` is let through (choice 10).
- `HttpxFetcher` takes `connect_timeout` and `read_timeout` keyword arguments (choice 5).
- `FakeFetcher` has `respond` and `fail`, and its promises have tests in `tests/test_fakes.py`.
- `html_response` and `http_response` have no `final_url` argument (choice 12).
- `tests/helpers.py` has `http_response` and `closed_port_url`, which the ticket did not name.
- `Response.media_type`, used by the gate.
- `HttpxFetcher` raises `RuntimeError` when used outside its `with` block, with a test.
- The `connect_timeout` test is skipped outside Linux.
- `docs/contributors/python-code-guidelines.md`: the httpx bullet names `webharvest.fetch` and the `TID251` rule.
- `docs/contributors/testing.md` gained a "Fakes and mocks" section. It also says `pytest-mock` is not a dependency, and that probes of real sites go in a ticket's Answer, not in `network` tests.
- The coverage gate in `scripts/test.sh` went from 92 % to 94 %.
- The `Response.headers` docstring says how repeated headers are joined.

## Comments

**2026-12-16, the human:** the contract question of choice 10 (`text/plain` and `text/markdown` skipped) goes to its own ticket: [Plain-text and Markdown responses](34-plain-text-markdown.md).
