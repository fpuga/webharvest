# Render and escalation

Type: task (HITL decision first, then AFK)
Status: resolved
Blocked by: 24
Label: wayfinder:task

## Question

Add the `Renderer` port, the escalation signals and `--render`.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) "Render"; [Choose the extraction strategy](06-extraction-strategy.md) §7 and the 2026-12-13 comment of 04 (`rendered` detail); [Relevance of Simon Willison's tooling](09-simonw-tooling-relevance.md) (headless error mapping, HAR).

Scope:

- **First, with the human:** the headless runtime (Playwright for Python, Playwright via Node, or Chrome `--dump-dom`/CDP directly), the map's "Headless runtime choice" fog. Record it in this ticket's Answer, and as an ADR if it is hard to reverse.
- `render.py`: `Renderer` Protocol, `Rendered(final_url, http_status, html, waited_for)`, `RenderError(diagnostic)`, `ChromeRenderer` (navigation errors mapped to fetch codes; 4xx/5xx → `http_error`; otherwise `render_error`).
- `escalation.py`: `SignalKind`, `EscalationSignal(kind, evidence)`, `escalation_signals(dom, main_content)` with 06's three signals.
- `harvest`: static fetch always first, then render on `always` or on a signal under `auto`; gate and `parse` of the rendered result; `rendered` and `render_unavailable`.
- `cli.py`: `--render auto|always|never`, `WEBHARVEST_RENDER`, `WEBHARVEST_CHROME`; `always` without Chrome exits 2 before any network work.
- Tests: `FakeRenderer`; `ChromeRenderer` in `integration` against `pytest-httpserver`, skipped with a reason when Chrome is missing.
- Bench: `SnapshotRenderer` (serves `rendered.html`).

## Answer

Resolved on 2026-12-20. Phase 1 with the human (the runtime and the wait condition, comment of that date and [ADR 0002](../../../docs/adr/0002-headless-runtime.md)); phase 2 AFK, test-first (`/tdd`), at the seams ADR 0001 and `docs/contributors/testing.md` fix: `escalation_signals` and `navigation_diagnostic` as `unit`, `ChromeRenderer` as `integration` against `pytest-httpserver` (skipped without Chrome), the flow through `harvest` with `FakeRenderer`, the flags through `cli.main`. Commits: `ccc5632` (code, docs, ADR), `b14d4ba` (skill). No decision of 04, 06, 12, 20, 34 or 42 was reopened; what this slice found against them is under "For the human".

### Phase 1: facts behind the choice (2026-12-20, Chrome 159.0.8154.112)

Checked with a local server and the prototypes in `../research/assets/29-headless-runtime/` (`server.py`, `cdp_pipe.py`, `pw_probe.py`):

- `--dump-dom`: no status, no final URL, exit 0 on a 404 with a body and on `net::ERR_NAME_NOT_RESOLVED` (only in Chrome's log); the DOM is taken at `load`, so a `setTimeout` of 300 ms was missing unless `--virtual-time-budget` was set. Its default user agent says `HeadlessChrome/159`.
- CDP over `--remote-debugging-pipe`, standard library only: status, final URL and headers of the main document, `Network.setUserAgentOverride`, and `Page.navigate`'s `errorText` (`ERR_NAME_NOT_RESOLVED`, `ERR_HTTP_RESPONSE_CODE_FAILURE` on an empty 404, `ERR_SSL_PROTOCOL_ERROR`, `ERR_UNSAFE_PORT` on port 1). Passing fds 3 and 4 works with `os.posix_spawn` file actions; `preexec_fn` fails (`close_fds` runs after it) and `dash` refuses fds above 9.
- Playwright 1.66.0 (1.66.1 is from 2026-12-18, inside the cooldown): the same facts with `executable_path`; a page polling every 200 ms reached the timeout under `networkidle` with its content loaded. 52 MB wheel, 167 MB installed, plus `greenlet` 3.5.6; `import playwright.sync_api` about 66 ms (`-X importtime`). Its docstrings: `networkidle` is "no network connections for at least 500 ms", `Response.headers` are lower case, `goto` does not throw on an HTTP error status.
- Live, with the CDP prototype: pgCompare pricing reached `load` at 0.9 s and network idle at 3.2 s, Devart ordering at 1.8 s and 2.4 s.

### What the package has now

- **`escalation.py`**: `SignalKind` (`loading indicator`, `empty SPA root`, `near-empty main content`), `EscalationSignal(kind, evidence)` whose `str` goes into the detail, `escalation_signals(dom, main_content)` on the untouched static `Dom`. Signal 1 as 06 §7 words it (`aria-busy="true"`, `role=status`, `role=progressbar` in the main content), evidence the first start tag and how many more; signal 2 any `#app`, `#root`, `#__next`, `#__nuxt` without visible text; signal 3 under `MIN_MAIN_CONTENT_CHARS` (200) characters of visible text in the main content.
- **`render.py`**: `Renderer`, `Rendered(final_url, http_status, headers, html, waited_for)`, `RenderError(diagnostic)`, `RenderMode`, `navigation_diagnostic(message)`, `find_chrome()` (`google-chrome`, `google-chrome-stable`, `chromium`, `chromium-browser`, `chrome` on the `PATH`, then the macOS apps), `ChromeRenderer(executable, *, timeout=45, settle=10)`. Chrome starts at the first render and stops at the end of the `with` block; a fresh browser context per page; `fetch.USER_AGENT` and its `Accept-Language`; `goto(wait_until="load")` within 45 s, then `wait_for_load_state("networkidle")` within 10 s and the 45 s left; `waited_for` is `network idle` or `network still busy 10 s after load`. A start failure is `render_unavailable` (`Chrome could not start: …`) for every page.
- **`harvest`**: `renderer: Renderer | None`, `HarvestRequest.render`. After the gate, a text page goes to `passthrough` as before; HTML is parsed, then rendered when due. The render's navigation takes the host's turn (`PoliteFetcher.take_turn`, new), its result becomes a `Response` gated like a static one, and the record, slug and frontmatter take its final URL and status. `rendered` (`<signals or --render always>; waited for <waited_for>`) or `render_unavailable` (`no Chrome found; <signals>`, or the start failure's detail) come before the extraction's diagnostics. Other `RenderError`s fail the page with their diagnostic, the static response in the record.
- **`cli.py` and `config.py`**: `--render MODE`, `WEBHARVEST_RENDER`, `WEBHARVEST_CHROME` (no flag; a path that is not a file is a configuration error); `--render always` without Chrome exits 2 before any request; no `ChromeRenderer` with `--render never`. `page --help`: 52 → 58 lines at 80 columns, within the cap of 60, which did not move. `webharvest help diagnostics` gains `render_error`, `rendered`, `render_unavailable` and two sentences (a rendered page's content, `final_url` and `http_status` are the render's; navigation errors take the fetch codes with Chrome's `net::ERR_…` text). The constants of 20 (user agent, 45 s, the host's interval) are not in `--help`.
- **Choices this ticket left open**:
  1. **Empty-body error status.** Chrome raises `net::ERR_HTTP_RESPONSE_CODE_FAILURE` instead of showing it; `ChromeRenderer` keeps the main document's response (Playwright's `response` event) and returns it with an empty DOM, so the gate reports `http_error` with the real number in `http_status` (tested against a local 404).
  2. **`Rendered.headers`**, not in the Scope's signature: the gate needs them to see a challenge in the render (`cf-mitigated`, `x-amzn-waf-action`).
  3. **The render loads the requested URL**, like the static fetch, so robots and redirects behave the same.
  4. **`final_url` is the HTTP one** (the main document's response URL), not `page.url`, which scripts can change with `pushState`.
  5. **`rendered` also on a failed page**, before `no_content`, when a render happened and its DOM had no content: it says a render was tried.
  6. **One `ChromeRenderer` per process**: Playwright's synchronous API refuses a second instance in a thread while one runs (found by the tests; `test_render_chrome_start.py` is a separate file for that reason).
- **Tests**: `tests/test_escalation.py` (20), `tests/test_render.py` (18), `tests/test_render_chrome.py` (9, `integration`) and `tests/test_render_chrome_start.py` (1), 6.5 s together on this machine, under testing.md's 10 s for a `browser` tier, `TestRender` in `tests/test_harvest.py` (13, the `--render always` text-page test 35 could not write among them) and in `tests/test_cli.py` (5, one with the real Chrome), `TestRender`/`TestChrome` in `tests/test_config.py`, `FakeRenderer` and its promises, `take_turn` in `tests/test_polite.py`. `harvest`'s and the CLI's other tests run with `--render never` (helper default, `WEBHARVEST_RENDER=never` in the `cli` fixture): their short pages fire signal 3.
- **Bench**: `SnapshotRenderer` in `bench/corpus.py` serves `rendered.html` and the `har` block of `meta.json`; `load_page(…, "rendered")` goes through it. `bench verify`: "results.json is up to date"; no output moved (the `har` final URLs equal the static ones on the six cases).
- **Docs**: ADR 0002; `architecture.md` (seam, flow, the render's rules, ports table, module map); `python-code-guidelines.md` (both bans); `corpus/README.md` and `capture.py` (Playwright now comes from the project).

### Probes

- **Signals on the 37 static snapshots** (`webharvest.dom.parse` + `DEFAULT_MAIN_CONTENT`, 2026-12-20): signal 1 on pgCompare pricing (4 `role=status aria-busy`) **and on postgresai-lock-timeout** (a reading-progress `role=progressbar` and an empty `role=status` live region), which 06's probe did not report; signal 2 on the two Devart docs pages, as 06 says; signal 3 on the five pages with no text at all (three challenges, Idera's Turnstile, xSQL's frameset). The shortest main content with text is 644 characters (devart-docs-discovery), hence 200.
- **Live, `webharvest page` 0.1.0, 2026-12-20**:

  | Run | Result |
  | --- | --- |
  | pgCompare pricing + Devart ordering, `auto` | exit 0 in 7.4 s. pgCompare `rendered` (`loading indicator <span role="status" aria-busy="true"> and 3 more; waited for network idle`): its corpus assertions all pass ("Subscription options", "No. of user licenses", `87/user/year`, no "Loading price"). Devart ordering not rendered (06's accepted miss): none of its three assertions. |
  | Devart ordering, `--render always` | exit 0 in 4.8 s, `rendered` (`--render always; waited for network idle`): all three assertions, prices $289.95 and $359.95. |
  | Postgres.ai lock timeout + Devart docs data sources, `auto` vs `never` | both `rendered`. Postgres.ai's Markdown is identical to the static one (a render that costs only time). Devart docs grows from 151 to 248 lines: a cookie banner, the site header and the sidebar, because the page marks no main region and its body is the main content. |

### For the human

1. **Signal 1 is broader than loading.** `role=status` and `role=progressbar` also mark live regions and reading-progress bars (Postgres.ai). The render was harmless there, but each one costs a Chrome start and seconds. Proposal (reopens 06 §7): fire on `aria-busy="true"` anywhere in the main content, and on `role=status`/`role=progressbar` only when it holds text or is itself `aria-busy`. The pgCompare case keeps firing.
2. **A failed render fails the page under `auto`** (04's table puts `render_error` under failed), even when the static HTML had content, which is then lost. Keeping the static content with `render_error` as a harvested diagnostic would change the contract.
3. **The contract grew without a version bump** (`--render`, two variables, three diagnostics in use); 0.1.0 stays, as in 35 and 43. `BREAKING CHANGE:` not used: adding options breaks no caller.
4. **The dependency** adds 167 MB to every install (ADR 0002's revisit triggers).

### Changes the ticket did not ask for

- `PoliteFetcher.take_turn`, so the render's navigation waits for its host's turn.
- `Rendered.headers`, for the gate.
- A ruff ban on importing `playwright` outside `render.py`, as httpx has.
- `.scratch` excluded from ruff (`ruff.toml`), as `AGENTS.md` already says; ruff had no Python file there before this ticket's prototypes.
- `corpus/capture.py` imports Playwright at the top, without `uv run --with playwright`, and `corpus/README.md` says so.
- `config._env_choice`, shared by `WEBHARVEST_LOG_LEVEL` and `WEBHARVEST_RENDER`.
- `harvest`'s per-page flow split into `_source`, `_html_source` and `_extracted` (ruff's branch and argument limits).
- `run` in `tests/test_harvest.py` defaults to `--render never`; the `cli` tests set `WEBHARVEST_RENDER=never`.
- `TestRender` in `tests/test_harvest.py` rather than a topic file: its `run` helper cannot move to `helpers.py` without an import cycle with `fakes.py`.

## Comments

**2026-12-16, from [ticket 37](37-code-docs-coherence.md).** `ChromeRenderer` is an adapter over a process: only `cli.py` builds it. Add `webharvest.render.ChromeRenderer` to ruff's `TID251` bans as `HttpxFetcher` is (`ruff.toml`), with the `noqa` on `cli.py`'s import line, and update `docs/contributors/architecture.md` (seam signature, per-page flow, ports table, module map) in the same commit.

**2026-12-17, from [ticket 38](38-skill-for-page.md).** Once 38 has written `skills/webharvest/SKILL.md`, this slice updates it in its own commit for what it adds (`--render`, the `rendered` and `render_unavailable` diagnostics, when an agent should force a render), as `AGENTS.md` requires when a change alters a documented fact. If this slice lands before 38, leave the skill to 38.

**2026-12-18, from [ticket 35](35-text-pages.md).** A text page is never rendered, also with `--render always` ([34](34-plain-text-markdown.md), decision 5: the gate decides on the real HTTP response). `harvest._extract` returns `passthrough(…)` for a text type before `parse`; put the render and the escalation on the HTML branch, and add the test 35 could not write while `renderer` was `None`: with `--render always`, a `text/plain` page is harvested as `passthrough(text/plain)` and the renderer gets no call.

**2026-12-18, from [Access options](20-access-options.md).** Values decided there, all constants with no flag or variable, kept out of `--help` (its decision 1):

- `ChromeRenderer` sends `fetch.USER_AGENT`, not headless Chrome's own (`HeadlessChrome`).
- **45 s per render**, from navigation to the DOM taken, Chrome's start-up not counted; a constant in `render.py`; on expiry `render_error` with the number in its `detail`.
- The render's **navigation waits for the host's 1 s interval** like any request ([30](30-politeness-robots.md)); the subresources Chrome loads are not throttled.
- To weigh when choosing the wait condition: with `networkidle`, a page that never goes quiet (analytics, long-polling) reaches 45 s and ends in `render_error` with its content loaded. 04's `render_error` on a wait timeout is not reopened.
- `--help` is getting a layout of its own in [Progressive disclosure for `--help`](42-help-progressive-disclosure.md); ideally settled before this slice adds `--render`'s text, though it does not block it.

**2026-12-18, from [Progressive disclosure for `--help`](42-help-progressive-disclosure.md).** Once [Help topics and a short `--help`](43-help-topics.md) lands, `--help` has two layers: a short `--help` per command, with a line cap measured at 80 columns, and `webharvest help <topic>` (`output`, `diagnostics`, `text-pages`). Land after it. This slice's flags and configuration rows go in its command's `--help`, raising the cap in the same commit with the human's approval (42, decision 6); what it adds for reading a result (new diagnostic codes, frontmatter fields) goes to `webharvest help diagnostics` or `webharvest help output`, a new topic only when the case asks for one (42, decision 2).

**2026-12-20, the headless runtime (decided by the human).** Playwright for Python (1.66.0, the newest outside the 7-day cooldown), driving the local Chrome through `executable_path`; and a render waits for `load`, then for the network to be idle (500 ms without a connection) or 10 s after `load`, whichever comes first, `render_error` only when `load` does not come within 45 s. Recorded as [ADR 0002](../../../docs/adr/0002-headless-runtime.md), with the facts checked for each option; the prototypes are in `../research/assets/29-headless-runtime/`. Rejected: CDP over `--remote-debugging-pipe` with the standard library (recommended by the agent: no dependency, about 250 lines of our own), Playwright through Node, `--dump-dom`; and `networkidle` alone (a page that never goes quiet fails at 45 s) or a fixed pause after `load`.

**2026-12-20, the human on "For the human".** (1) Approved, as a variant: the rule proposed ("a status or progress bar only with text or `aria-busy`") would not have spared Postgres.ai, whose progress bar holds visible text (`░░░░0%`, in `aria-hidden` spans), so a progress bar fires only without `aria-valuenow` (indeterminate, WAI-ARIA 1.2) and a status only with text; comment in [06](06-extraction-strategy.md). (2) Explained to the human, no change. (3) 0.1.0 stays, no `BREAKING CHANGE:`. (4) The 167 MB dependency is accepted, under ADR 0002's revisit triggers.

**2026-12-20, the human on point 2: option (b).** Under `auto`, a failed render keeps the static content with `render_error`, its detail starting with the failure's own code; with `--render always` it still fails. Amendment recorded in [04](04-output-contract.md); `webharvest help diagnostics`, the skill and `architecture.md` updated. The human also asked for [44](44-escalation-corpus.md), escalation cases in the corpus, blocked by 33.

**2026-12-20, code review of this slice (standards and spec), fixed in its own commits, rewritten.** The human asked to fix every finding but two (below):

- **Standards.** The CLI test that drives Chrome is `integration`, in `tests/test_cli_chrome.py`. `ChromeRenderer` takes `monotonic`. Every Playwright error after the start is a `render_error`: a page that navigates away after `load` made `page.content()` raise "Unable to retrieve content because the page is navigating" through `harvest` (probed against a local server); a Chrome killed between two renders is the test (`tests/test_chrome_process.py`).
- **Smells.** The adapter moved to `chrome.py`, the only module that imports Playwright; `render.py` is the port, with `RenderMode`, so `config` no longer loads Playwright. `RenderMode.uses_browser` and `required` replace the switches on the mode in `cli.py` and `harvest`. `render_reason`, `render_page` and `UnusableRenderError` (one diagnostic, `static_kept`) went to `escalation.py`, `Rendered.as_response` to `render.py`. `harvest`'s flow lost `_Source`'s `Dom | str` (`_Html`, `_Content`, `_Harvest`). `_env_log_level` inlined; `Settings` and `resolve_settings` have no default for the render. `SnapshotRenderer` keeps its interface for [33](33-webharvest-bench-subject.md); `load_page` reads the capture through the same function, without a second check.
- **Spec.** (1) As under Standards. (2) With `--render always`, a Chrome that cannot start fails the page with `render_unavailable`, as 04's amendment says of a failed render; before, it kept the static content. (3) A page `--render always` fails without a rendered response has no `final_url` or `http_status`, like a failed fetch; before, it showed the static response's 200 beside, for instance, `http_error`. (4) Under `auto`, a render without content keeps the static content with `render_error` (`no_content: …`), as option (b) does for the other failures; with `--render always` it still fails with `rendered` then `no_content` (choice 5). (5) `WEBHARVEST_CHROME` is checked only when the mode may render. The missing test, `--render always` with a Chrome that cannot start, is written. `webharvest help diagnostics`, the skill and `architecture.md` follow.
- **Found by the fix, fixed at the human's request.** `page.content()` waits for a navigation the page started after `load`: one to a host that does not answer held the render 134 s past its settling (probed with Chrome 159), beyond ticket 20's 45 s. `ChromeRenderer` now stops what the page still loads (CDP `Page.stopLoading`, as the Stop button; `window.stop()` waited as long) and takes the DOM of the page it loaded, whose URL is the record's `final_url`; a test in `tests/test_chrome_browser.py` hung without it.
- **Not changed, by the human's choice:** no `BREAKING CHANGE:` footer, and the note of `ccc5632` (`feat(render)`) that the skill's test fails until the next commit.
