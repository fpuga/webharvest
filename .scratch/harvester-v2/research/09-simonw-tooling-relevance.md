# Research 09: Relevance of Simon Willison's tooling to webharvest

Resolves [`issues/09-simonw-tooling-relevance.md`](../issues/09-simonw-tooling-relevance.md). Snapshot date: **2026-12-10**.

**Scope.** I covered shot-scraper (`html`, `javascript`, `har`, `accessibility`, `auth`, `multi`), showboat (with datasette-showboat), chartroom and files-to-prompt. I also checked directly related tools where they bear on a planned webharvest piece: strip-tags, rodney (the browser CLI that showboat uses), and the `llm` fragment-loader plugin `llm-fragments-reader`.

**Evidence labels:**

- **`gh`**: GitHub API (`gh api repos/...`, `/releases`, `gh issue list`, `gh search issues`).
- **`code`**: I read the source in a clone under the scratchpad.
- **`help`**: I ran `uvx <tool> --help` (the uv cache was confined to the scratchpad).
- **`run`**: I ran the tool locally against the research-02 fixtures or a throwaway local page, using Chrome 158 through Playwright `channel="chrome"`. No browser was downloaded.
- **`docs`**: README, docs or blog post. This is the author's claim, not checked.
- **`(unverified)`**: I could not confirm it from a primary source.

---

## Summary

| Tool                     | What it is                                                                                                      | Maintenance (`gh`)                                                | Verdict                                                                                                                  |
| ------------------------ | --------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| **shot-scraper** 1.12    | Python and click CLI over Playwright: screenshots, `html`, `javascript`, `har`, `accessibility`, `pdf`, `video` | active: 2.6k★, v1.12 2026-09-13, last push 2026-12-07, Apache-2.0 | **Borrow ideas.** Optionally use it as a zero-code headless config in the benchmark. **Do not adopt it as a component.** |
| **showboat** 0.6.1       | Go CLI that builds executable Markdown demo documents (`init/note/exec/image/pop/verify/extract`)               | dormant: 1.3k★, v0.6.1 2026-02-23, no commits since               | **Borrow the idea** (verifiable results document). Optionally use it as a dev tool. Not a dependency.                    |
| datasette-showboat 0.1a2 | Datasette plugin that receives `SHOWBOAT_REMOTE_URL` posts                                                      | alpha: 7★                                                         | **Ignore.**                                                                                                              |
| **chartroom** 0.2.1      | click and matplotlib chart CLI with generated alt text and `-f path\|markdown\|html\|json\|alt`                 | dormant: 51★, all releases 2026-02-14                             | **Ignore as a component.** Borrow the `-f` output-format and data-derived alt-text ideas.                                |
| **files-to-prompt** 0.6  | Concatenates files into one prompt (plain, `--cxml`, `--markdown`)                                              | stale: 2.8k★, last release and push 2025-02-19, 37 open issues    | **Ignore as a component.** Agents compose it themselves. Borrow fence escalation; avoid its implicit-stdin trap.         |
| strip-tags 0.6           | BeautifulSoup HTML to text with selectors                                                                       | stale: 367★, 2025-02-28                                           | **Ignore.** It has one cautionary lesson for the DOM pre-pass.                                                           |
| rodney 0.4.0             | Go and go-rod CLI that keeps a persistent Chrome session                                                        | dormant: 770★, last push 2026-03-12                               | **Ignore as a component.** Borrow the "wait stable / wait idle" readiness idea.                                          |
| llm-fragments-reader     | `llm -f reader:URL` through Jina Reader                                                                         | 19★, 2025-05                                                      | **Ignore.** It does suggest a cheap future consumer seam.                                                                |

**Top 3 ideas:**

1. **Benchmark snapshots of JS-rendered pages as HAR, replayed offline with Playwright `route_from_har`.** This is the shot-scraper `har` idea, applied with our own script. I recorded a page whose content arrives by `fetch()`, killed the origin server, and replayed it: the XHR content still rendered (`run`). A static HTML snapshot cannot reproduce the headless path; a HAR can. This feeds [03](../issues/03-build-corpus.md) and [05](../issues/05-run-benchmark.md).
2. **Map headless navigation failures to diagnostics explicitly.** shot-scraper shows the failure modes webharvest must avoid (`run`):
   - By default it writes a 404 page's body with exit 0.
   - It raises a raw Python traceback for DNS failures (`net::ERR_NAME_NOT_RESOLVED`).
   - With Chrome, `page.goto()` raises `net::ERR_HTTP_RESPONSE_CODE_FAILURE` for an empty-body 404 instead of returning a response, so `--fail`/`--skip` never take effect.

   The headless escalation layer needs its own `net::ERR_*` → status-code table, feeding [04](../issues/04-output-contract.md) and [06](../issues/06-extraction-strategy.md).

3. **A verifiable "show your work" benchmark report** in the style of showboat `exec` + `verify`. Commit a results document whose blocks are re-runnable commands with their captured output. A `verify` mode re-runs them offline against the snapshots and fails on any diff. This only works if the verified output is deterministic: no timings or timestamps (`run`: showboat compares output byte for byte; its issue #13 about this is still open). This feeds [05](../issues/05-run-benchmark.md).

Runner-up: **Playwright `aria_snapshot()`**, which is what shot-scraper `accessibility` uses. It is a cheap oracle for the accessible-name part of the DOM pre-pass and the loss detector. On the research-02 fixture it turned the SVG `aria-label` and the `<img alt>` checkmarks into cell text "Yes"/"No". It left the CSS-icon and `td.checked` cells empty, which confirms research 02's finding (`run`).

---

## 1. shot-scraper

### What it is and its status

- A Python CLI (click, with `click-default-group` so that `shot` is the default command), depending on `PyYAML`, `pydantic` and `playwright>=1.64.0`, with `requires-python >=3.11` and `uv_build` (`code`: `pyproject.toml`).
- Subcommands: `shot*`, `accessibility`, `auth`, `har`, `html`, `install`, `javascript`, `multi`, `pdf`, `video` (`help`, v1.12).
- 2,621★, Apache-2.0, 66 open issues and PRs, last push 2026-12-07, v1.12 on 2026-09-13 (`gh`).
- 297 commits: 174 in 2022, then 26–42 a year through 2026 (`code`: `git log`). It is maintained, but in bursts.
- It has **no supported Python API**: issue #145 "Add a high level Python API" is still open (`gh`). Using it as a component therefore means running it as a subprocess and depending on its CLI surface.

### How it works internally (`code`: `shot_scraper/cli.py`)

- **Browser launch:** `_browser_context()` calls `p.chromium|firefox|webkit.launch(headless=not interactive, args=…)`. For `-b chrome` or `chrome-beta` it passes `channel=browser` to `chromium.launch`, so it reuses the **system Chrome** without downloading browsers (`run`: `shot-scraper html -b chrome` worked with Chrome 158 and no `shot-scraper install`). It builds a new context with `storage_state` (`--auth`), `user_agent`, `bypass_csp`, `http_credentials` (Basic auth), `record_har_path` and the viewport.
- **`html`:** `page.goto(url)` (Playwright's default `wait_until="load"`; the error log shows `waiting until "load"`, `run`), then an optional `time.sleep(wait/1000)`, an optional `page.evaluate(js)`, then `page.content()` or the `outerHTML` of the first `-s` selector match. `html` has **no `--wait-for`** (`help` + `code`), unlike `shot`, `har` and `pdf`, which call `page.wait_for_function(expr)`. Only a fixed sleep is available for `html`.
- **`javascript`:** `page.evaluate(expr)`, with the result dumped as JSON (`-r` for raw strings). An expression that returns a Promise is awaited, and an `async () => {}` form allows `await import(...)`. JS errors become `ClickException`, which exits 1 (`code`, `docs`).
  - The documented Readability recipe does `await import('https://cdn.jsdelivr.net/npm/@mozilla/readability@0.6.0/+esm')` **at run time from a CDN** and may need `--bypass-csp` (`docs`: `docs/javascript.md:70-117,171-197`).
  - `-i gh:user/script` fetches `https://raw.githubusercontent.com/<user>/<repo>/main/<file>.js`, which is **unpinned (branch `main`)** (`code`: `utils.load_github_script`).
- **`har`:** `new_context(record_har_path=…)`, `goto`, optional wait/JS/`wait_for`, then `context.close()` to flush. `-x` extracts each HAR entry's body (base64 or `_file` in a zip) into files named by URL and content-type (`code`: `_extract_har_resources`). **`har` has no `-b/--browser` option**, so it needs Playwright's bundled Chromium (`code`: options list; `help`).
- **`accessibility`:** `page.locator("body").aria_snapshot()`, which returns YAML that it converts to JSON (`code`). It also lacks `-b`. `run` failed with "No such option '-b'".
- **`auth`:** opens a headed browser, waits for Enter, saves `context.storage_state()` to a JSON file and `chmod 600`s it (`code`).
- **`shot --log-requests`:** writes JSONL per response (`method, url, status, size, timing`) (`code`: `take_shot.on_response`). This is useful as a model for headless diagnostics.
- **HTTP errors:** `skip_or_fail()` inspects only the main-document `response.status`:
  - `--skip` prints to stderr and exits 0;
  - `--fail` exits 1;
  - **neither flag: the error page is saved silently with exit 0** (`run`: a 404 page on simonwillison.net was written to `c.html`, exit 0).
  - Only `TimeoutError` is caught around `goto`. Other Playwright errors escape as tracebacks (`run`: `net::ERR_NAME_NOT_RESOLVED` on `https://nonexistent.invalid/`; `net::ERR_HTTP_RESPONSE_CODE_FAILURE` on an empty-body 404 with `--fail`, which still exits 1, but with a traceback rather than a diagnostic). The open issue #117 "Need option to skip errors other than http error" covers this (`gh`).
- **Default UA:** headless Chrome reports `… HeadlessChrome/158.0.0.0 …` (`run`: `javascript … "navigator.userAgent"`). `--user-agent` overrides it.
- **Rendering check:** on `02-smoke-fixture-js.html`, `html -b chrome` returned the JS-injected `<li>JSRENDERED-MARKER</li>` in about 2 s wall-clock, including `uvx` start-up (`run`).

### Reusable ideas → tickets

| Idea                                                                                                                                                                                                                                                                  | Ticket                                                                           | Note                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Record JS-rendered corpus cases as **HAR** (`record_har_path`), replay with `context.route_from_har(har, not_found="abort")`                                                                                                                                          | [03](../issues/03-build-corpus.md), [05](../issues/05-run-benchmark.md)          | `run`: recorded a `fetch()`-driven page, killed the server, replay still rendered `XHR-MARKER-42`. Playwright 1.65.3 also offers `record_har_content="attach"\|"embed"\|"omit"` and `record_har_mode="full"\|"minimal"` (`code`: `sync_api/_generated.py`). HARs contain third-party bodies, so keep them in the gitignored snapshot dir, never committed. Use our own script with `channel="chrome"`, because `shot-scraper har` cannot select a browser. |
| A **`net::ERR_*` → diagnostic status** table for the headless path (`ERR_NAME_NOT_RESOLVED` → `dns_error`, `ERR_HTTP_RESPONSE_CODE_FAILURE` → `http_4xx/5xx` from the response listener, timeouts → `render_timeout`, …), and never "save the error page with exit 0" | [04](../issues/04-output-contract.md), [06](../issues/06-extraction-strategy.md) | shot-scraper is the counter-example (`run`). Capture the main-document status from a `page.on("response")` listener as well as from the `goto` return value, because Chrome raises instead of returning for empty-body 4xx.                                                                                                                                                                                                                                |
| **Per-request JSONL log** (`method, url, status, size, timing`) as an optional diagnostics artefact for headless runs                                                                                                                                                 | [04](../issues/04-output-contract.md)                                            | Shows blocked or failed XHRs (WAF on the API but not the HTML, for example) without guessing.                                                                                                                                                                                                                                                                                                                                                              |
| **Readiness waits** expressed as a JS predicate (`wait_for_function`) plus a timeout, rather than only fixed sleeps                                                                                                                                                   | [06](../issues/06-extraction-strategy.md)                                        | shot-scraper's `html` has only `--wait` ms, a gap to avoid. Rodney adds DOM-stable and network-idle waits (§6).                                                                                                                                                                                                                                                                                                                                            |
| **JS probes for structural counts on the rendered DOM** (`javascript` returning JSON: `{li: 10, svg: 1}` on the fixture, `run`)                                                                                                                                       | [06](../issues/06-extraction-strategy.md)                                        | The loss detector can count `li`/`td`/`img`/headings in the rendered main content and compare them with the Markdown.                                                                                                                                                                                                                                                                                                                                      |
| **`aria_snapshot()` as an accessible-name oracle**                                                                                                                                                                                                                    | [05](../issues/05-run-benchmark.md), [06](../issues/06-extraction-strategy.md)   | `run` on the fixture table: SVG `aria-label="Yes"` → `cell "Yes"`, `<img alt>` → `cell "Yes"/"No"`; CSS-icon and `td.checked` → empty `cell`. Useful as a reference for what a careful pre-pass should recover. It does not help class-only icons.                                                                                                                                                                                                         |
| Inject **vendored, version-pinned** JS (`page.add_script_tag(path=…)`) instead of shot-scraper's CDN `import()` or `gh:` scripts                                                                                                                                      | [05](../issues/05-run-benchmark.md)                                              | This gives Readability.js on the live rendered DOM with no Node, while staying offline and reproducible. The CDN and `main`-branch loading is a reproducibility and supply-chain risk.                                                                                                                                                                                                                                                                     |
| As a **zero-code benchmark config**: `uvx shot-scraper html -b chrome URL -j '<expand details/scroll>'` → any extractor                                                                                                                                               | [05](../issues/05-run-benchmark.md)                                              | It is cheap to try before writing the headless module. It has no advantage over research 02's `chrome --dump-dom`, except the JS pre-hook.                                                                                                                                                                                                                                                                                                                 |
| `--auth storage_state.json` (made interactively, file `chmod 600`)                                                                                                                                                                                                    | not in the map (future)                                                          | Only relevant if authenticated harvesting such as Confluence ever comes into scope. Fits the "secrets never as flags" convention from 01.                                                                                                                                                                                                                                                                                                                  |

### Risks and conflicts

- **"No challenge evasion":** shot-scraper does no stealth, so there is no conflict. Its `--bypass-csp` modifies page security, but it only matters for in-page script injection. How a vendored script survives strict CSPs is still open: a `<script>` tag inserted by `add_script_tag` may be blocked, while evaluating the bundle source through `page.evaluate` may not be subject to page CSP (both `(unverified)`). Test both on a strict-CSP corpus page before relying on either.
- **Normal browser UA:** headless Chrome advertises `HeadlessChrome` (`run`). The map's "normal browser User-Agent" applies to the headless path too. That is honest UA configuration, not evasion.
- **Component lock-in:** there is no Python API (#145), and the subcommand capabilities are uneven (`html` has no `--wait-for`; `har` and `accessibility` have no `-b`). Owning about 50 lines of Playwright gives webharvest full control over diagnostics. Playwright itself remains the runtime choice deferred in the map's "Headless runtime choice".

**Verdict: borrow ideas.** Optionally use it as a benchmark-only headless config. **Do not adopt it as a component.**

---

## 2. showboat (and datasette-showboat)

### What it is and its status

- A Go CLI (≈3k LOC including tests). Commands: `init`, `note`, `exec`, `image`, `pop`, `verify`, `extract`; `--workdir` (`help`, v0.6.1).
- It is distributed on PyPI as a wheel built with `go-to-wheel` (`code`: `.github/workflows/publish.yml`), so `uvx showboat` works (`run`).
- 1,270★, Apache-2.0, 19 open issues, v0.6.1 on 2026-02-23. 36 commits, all between 2026-02-06 and 2026-02-23 (`gh`, `code`). **No development for about 10 months.**
- datasette-showboat: 7★, 0.1a2 on 2026-03-27 (`gh`).

### How it works (`code` + `run`)

- **Document format:**
  - `# Title`, then `*<ISO timestamp> by Showboat <ver>*`, then `<!-- showboat-id: <uuid> -->`.
  - Then a sequence of blocks: notes (plain Markdown), code blocks (` ```bash `) each followed by an ` ```output ` block, and image blocks (` ```bash {image} ` followed by `![alt](file)`).
  - `markdown/parser.go` parses only this format; fences with more backticks are supported.
- **`exec`:** runs `exec.Command(lang, "-c", code)`, so the language must be an interpreter that accepts `-c` (bash, python3). Stdout and stderr are combined. The output is printed and the tool **exits with the command's exit code**, and the block is appended regardless. `pop` removes a failed entry (`code`: `exec/runner.go`; `help`).
- **`verify`:** re-executes every non-image code block and compares the output **byte for byte** with the stored output block. It prints the diffs and exits 1 on any mismatch. `--output` writes an updated copy. It ignores exit codes (`code`: `cmd/verify.go`). `run`: a block containing `date +%N` made `verify` exit 1 with `block 4: expected … actual …`.
- **`extract`:** emits the shell commands that would rebuild the document (`run`).
- **`SHOWBOAT_REMOTE_URL`:** when set, each command also POSTs its fragment (`uuid`, `command`, `markdown`/`language`/`output`, multipart images) to that URL. Remote failures only warn (`code`: `cmd/remote.go`).
- **Known weaknesses:** these open issues are relevant (`gh`):
  - #13: no way to make timing-dependent output stable;
  - #12: agents can cheat by editing the Markdown directly;
  - #36: `verify` ignores the original `--workdir` and runs in the caller's cwd ("data loss risk");
  - #29: CRLF output breaks verify;
  - #37: output without a trailing newline produces invalid blocks;
  - #21: `pop` fails on lines over 64 KB (a bufio limit).

### Reusable ideas → tickets

| Idea                                                                                                                                                                                                                      | Ticket                                                   | Note                                                                                                                                                                                                                                                                              |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A **verifiable results document**: a committed `bench/RESULTS.md` (or a per-pattern report) where each section is "command, then captured output", plus a `bench verify` that re-runs offline against snapshots and diffs | [05](../issues/05-run-benchmark.md)                      | Generate it from a machine-readable `results.json` rather than through showboat's append-only CLI. Exclude runtimes and timestamps from the verified part (record runtime in a separate, unverified column or file). Otherwise verify always fails (`run`; #13).                  |
| **Exec mirrors the exit code; pop undoes**                                                                                                                                                                                | [04](../issues/04-output-contract.md)                    | This confirms convention 01's "exit code carries the outcome". Diagnostics must be complete in the output even on failure.                                                                                                                                                        |
| **The help text is the agent manual**, kept in `help.txt` and cog-injected into the README                                                                                                                                | [08](../issues/08-scaffolding-decisions.md)              | Both showboat (`README` via cog, commit "Use cog to auto-generate --help output in README") and shot-scraper (`docs/*.md` contain `import cog … CliRunner`) use cog. This is a cheap way to keep README, help and tests in sync, complementing 01's "test asserts help contents". |
| **A human-readable demo of the diagnostics** (`showboat exec demo.md bash "webharvest … fixtures/waf.html"`)                                                                                                              | [08](../issues/08-scaffolding-decisions.md) (docs shape) | Optional. Use it as a dev tool through `uvx`, not as a dependency.                                                                                                                                                                                                                |
| Env-var webhook (`SHOWBOAT_REMOTE_URL`)                                                                                                                                                                                   | —                                                        | Not relevant: webharvest has no streaming consumer. **Ignore.**                                                                                                                                                                                                                   |

### Risks and conflicts

- Byte-for-byte verification against **live** URLs is meaningless, because pages drift. It must run only on the gitignored snapshots and fixtures, which matches the map's corpus design.
- showboat's own document cannot express "must-contain" assertions; it only diffs whole outputs. The corpus manifest (03) remains the source of truth for assertions, and the results document is only a rendered, re-checkable view of it.

**Verdict: borrow the idea; showboat is at most an optional dev tool.** datasette-showboat: **ignore.**

---

## 3. chartroom

### Status and internals

- 51★, Apache-2.0, 3 open issues. Releases 0.1, 0.2 and 0.2.1 all came out on 2026-02-14, and the last push was 2026-02-15 (`gh`).
- Dependencies: `click` and `matplotlib` (`code`). The first `uvx` run downloaded about 40 MB (numpy, matplotlib, pillow, fonttools) and rebuilt the font cache (`run`).
- Commands: `bar`, `line`, `scatter`, `pie`, `histogram`. It reads `--csv/--tsv/--json/--jsonl` or `--sql DB QUERY` (`help`).
- **Output contract:** the image is written to `-o` (default `chart.png`). Stdout is controlled by `-f`:
  - `path`: the absolute path (default);
  - `markdown`: `![alt](path)`;
  - `html`;
  - `json`: `{"path", "alt"}`;
  - `alt`: the alt text only.
- **Alt text is generated from the data** unless `--alt` is given (`help`, `code`: `_generate_alt_text`/`_describe_chart`). `run`: `-f alt` gave "Bar chart of passed by extractor — trafilatura: 7, defuddle: 9". `-f markdown` gave `![…](/abs/path/r2.png)`.

### Reusable ideas → tickets

- **Print the artefact reference in the form the consumer embeds** (`-f path|markdown|json`). This could apply to `--download-images` (print the Markdown image refs) and to the run manifest path. It feeds [04](../issues/04-output-contract.md).
- **Derive descriptive text from the data, deterministically.** If the benchmark report (05) includes charts, generate the alt text from the result rows so that a showboat-style `verify` can diff it as text. Images cannot be diffed (showboat skips image blocks; open issue #14).
- The benchmark report itself should stay a **Markdown table** (case × extractor) per [05](../issues/05-run-benchmark.md), because a table is what both LLM agents and humans read. A per-pattern bar chart is optional decoration.

**Verdict: ignore as a component** (matplotlib is a heavy dependency for a dev tool, the project is dormant, and Markdown tables suffice). **Borrow** the `-f` output-format and data-derived alt-text ideas.

---

## 4. files-to-prompt

### Status and internals

- 2,809★, Apache-2.0, 37 open issues. The latest release, 0.6, and the last push were both on 2025-02-19 (`gh`). 34 commits. One 334-line module (`code`).
- **Output formats** (`code`: `print_default`/`print_as_xml`/`print_as_markdown`; `run`):
  - **Default:** `path`, `---`, content, blank line, `---`.
  - **`--cxml`:** `<documents><document index="N"><source>path</source><document_content>…</document_content></document></documents>`. The `--help` text documents a different shape (`<document path="…">`), so **the help text does not match the code** (`help` vs `code`).
  - **The cxml mode does not escape content:** a file containing `</document_content>` is emitted verbatim (`run`). The author chose this deliberately, worried that entity escaping or CDATA would confuse models (issue #41, closed) (`gh`).
  - **`--markdown`:** the path, then a fenced block. **The fence grows** (` ` ``, …) while the content contains the current fence (`code`; `run`: a file with three backticks inside got a 4-backtick fence). The language comes from a 14-entry extension map, so `.md` gets no language.
  - `-n` adds line numbers.
- **Traversal:** `os.walk`. Hidden files are skipped unless `--include-hidden`. `.gitignore` is matched with `fnmatch` on **basenames only** (no negation, no anchored paths), and rules accumulate across directories. Files that are not UTF-8 are skipped with a red warning (`code`).
- **Implicit stdin:** paths are _also_ read from stdin whenever `sys.stdin.isatty()` is false, even when path arguments are given (`code`: `read_paths_from_stdin`). `run`: under an agent harness, where stdin is a non-TTY pipe left open, `files-to-prompt d -c` **hung until it was killed**. It worked with `</dev/null`.

### Relevance

- webharvest writes a **directory of Markdown files plus an index and manifest** (map, [04](../issues/04-output-contract.md)). Consumers who want a single prompt can pipe it: `files-to-prompt out/ --cxml </dev/null`. **Composition beats a built-in bundle mode**, and it keeps 01's "full output to disk, capped stdout summary".
- **Borrow fence escalation:** wherever webharvest embeds raw text in Markdown (diagnostic excerpts, `<pre>` blocks the converter emits, quoted HTML in reduced fixtures for [07](../issues/07-upstream-triage.md)), choose a fence longer than any backtick run in the content.
- **Avoid its trap:** never read stdin implicitly. Accept `-` explicitly (also convention 01, but files-to-prompt shows the failure concretely).
- Documentation drift between `--help` and the code is the failure that 01's "test asserts help contents" exists to prevent.

**Verdict: ignore as a component** (consumers can compose it); **borrow** fence escalation; do not copy its implicit-stdin behaviour.

---

## 5. strip-tags (related)

- BeautifulSoup with html5lib; 367★; 0.6 on 2025-02-28 (`gh`, `code`). It outputs text, not Markdown.
- Before extracting text from the selected elements (`code`: `lib.strip_tags`), it does three things:
  - removes `-r` selectors;
  - removes `DISPLAY_NONE_SELECTORS` (`[hidden]`, `head`, `meta`, `input[type=hidden]`, …);
  - replaces `img[alt]` with its alt text.
- **Lesson for the DOM pre-pass** ([06](../issues/06-extraction-strategy.md), map "DOM pre-pass"): `img[alt]` → text duplicates what webharvest's own pre-pass plans for icon images (while ordinary images must keep the `![alt](src)` placeholder per the map). **Do not copy the blanket `[hidden]` removal.** Tabbed documentation widgets often hold inactive panels in `hidden` elements, and those are real content (`(unverified)` generalisation, but worth a corpus case in [03](../issues/03-build-corpus.md)). The pre-pass should unhide them, as it does for `<details>`.

**Verdict: ignore.**

---

## 6. rodney (related: showboat's browser companion)

- Go CLI on `go-rod` v0.116.2. 770★, Apache-2.0, 36 open issues; v0.4.0 on 2026-02-17; last push 2026-03-12 (`gh`, `code`: `go.mod`).
- **Stateful:** `rodney start` launches Chrome with `Leakless(false)` so it **survives the CLI exit**. The state lives in `~/.rodney` or `./.rodney`. Every command connects to that session (`help`, `code`). The launch flags hard-code `no-sandbox` and `single-process` (`code`: `main.go:377-383`). `ROD_CHROME_BIN` selects the binary; otherwise go-rod's launcher looks for a browser or downloads one (go-rod behaviour, `(unverified)`).
- **Readiness waits:** `waitload`, `waitstable` (`page.MustWaitStable()`, DOM stabilisation), `waitidle` (`MustWaitIdle()`, network idle), `wait <selector>` (`code`). Exit codes: `0` ok, `1` check failed, `2` error (`help`).
- **Relevance:** the stateful-daemon model, the Go toolchain and the disabled sandbox all conflict with webharvest's one-shot Python orchestrator. The **wait vocabulary** is the useful part. For the escalation trigger ([06](../issues/06-extraction-strategy.md)), combine `load`, then network idle **or** DOM stable (bounded by a timeout), then an optional selector or predicate. Report which condition ended the wait in the diagnostics (for example `render_wait: dom_stable@1.8s` vs `render_wait: timeout`).

**Verdict: ignore as a component; borrow the wait strategy and its reporting.**

---

## 7. `llm` fragment plugins (related)

- `llm-fragments-reader` is 21 lines: `@llm.hookimpl register_fragment_loaders(register)` → `register("reader", loader)`. The loader GETs `https://r.jina.ai/<url>`, raises `ValueError` on a non-200 response, and returns `llm.Fragment(text, url)` (`code`). 19★, last push 2025-05-08 (`gh`).
- **Relevance:** this confirms the map's position that Jina is a remote ceiling, not a component. As a **future consumer seam** (outside v2), a webharvest Python entry point `harvest(url) -> (markdown, source_url, diagnostics)` would make an `llm -f webharvest:URL` plugin about 10 lines long. That argues for keeping a small, pure library API behind the CLI, which is already convention 01 #2 ("thin CLI over pure logic"), relevant to [08](../issues/08-scaffolding-decisions.md).

**Verdict: ignore for v2.** Note the seam.

---

## Architecture ideas worth stealing

1. **Snapshot = HAR, not just HTML, for anything that needs rendering.** `record_har_path` at capture time and `route_from_har(not_found="abort")` at benchmark time make the headless family as reproducible as the static one (`run`). Keep HARs gitignored, with a capture date, next to the HTML snapshot ([03](../issues/03-build-corpus.md), [05](../issues/05-run-benchmark.md)).
2. **Diagnostics are first-class output, never a traceback or a silent exit 0.** Translate every Playwright `net::ERR_*` and every main-document status into the [04](../issues/04-output-contract.md) status vocabulary. Optionally emit a per-request JSONL log (from shot-scraper's `--log-requests`). Record which readiness condition ended a render (from rodney's waits).
3. **"Show your work" = a re-runnable results document plus `verify`.** This is showboat's pattern with deterministic output only: results JSON → Markdown report → `bench verify` re-runs offline and diffs ([05](../issues/05-run-benchmark.md)). Runtimes are kept, but outside the verified text.
4. **Help is the agent manual, and it is generated into the docs.** cog-injected `--help` in the README (showboat, shot-scraper) plus a test asserting the key help contents (convention 01). files-to-prompt's help/code mismatch is the cautionary example ([08](../issues/08-scaffolding-decisions.md)).
5. **Artefact commands print the reference in the consumer's format** (chartroom `-f path|markdown|json`), and **Markdown embedding escalates its fences** (files-to-prompt) ([04](../issues/04-output-contract.md)).
6. **Use the browser's own semantics as an oracle:** `aria_snapshot()` and a JS structural-count probe on the rendered DOM give the loss detector a reference that does not depend on any extractor's heuristics ([06](../issues/06-extraction-strategy.md)).
7. **Never read stdin implicitly** (files-to-prompt hangs under agent harnesses, `run`), and **pin injected JS locally** (not shot-scraper's CDN `import()` or `gh:` `main`-branch loading).

---

## Appendix: commands run

All of these ran in `/tmp/claude-1000/s/314039043806/scratchpad/` with `UV_CACHE_DIR` set to the scratchpad:

- `uvx shot-scraper --version|--help`, `html --help`.
- `uvx shot-scraper html -b chrome <02-smoke-fixture-js.html>`.
- `… html -b chrome https://httpbin.org/status/404 [--fail]`.
- `… html -b chrome https://nonexistent.invalid/`.
- `… html -b chrome https://simonwillison.net/this-does-not-exist-xyz/ [--fail|--skip]`.
- `… javascript -b chrome <fixture> "navigator.userAgent"` and a structural-count probe.
- `uvx showboat init/note/exec/verify/extract` on a throwaway doc.
- `uvx chartroom bar --csv … -f alt|markdown`.
- `files-to-prompt d -c|-m` (with `</dev/null`; without it, it hung).
- A Playwright 1.65.3 script (`uv run --no-project --with playwright==1.65.3 python -I`, `channel="chrome"`) that recorded a HAR from a local `python3 -m http.server` page loading `data.json` by `fetch()`, then replayed it with the server stopped (output: `replay 200 XHR-MARKER-42`), and one that called `aria_snapshot()` on the research-02 fixture table.

Clones: `/tmp/claude-1000/s/314039043806/scratchpad/simonw/{shot-scraper,showboat,chartroom,files-to-prompt,strip-tags,rodney,llm-fragments-reader}`.
