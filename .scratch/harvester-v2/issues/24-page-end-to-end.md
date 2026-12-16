# `webharvest page` end to end

Type: task (AFK)
Status: resolved
Blocked by: 22, 23
Label: wayfinder:task

## Question

Make `webharvest page URL… --out-dir DIR` work end to end with the minimal pipeline: the tracer bullet every later slice deepens.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) in full (it owns everything `--help` documents); `docs/contributors/cli.md`.

Scope:

- `harvest.py`: `HarvestRequest`, `HarvestReport`, `harvest(request, *, fetcher, renderer)`: one loop over a minimal `Frontier` (`crawl.py`, page mode, discovery off), static fetch → gate → `parse` → `extract` with `DEFAULT_EXTRACTOR` → write. `renderer` is accepted and unused until [29](29-render-escalation.md).
- `manifest.py`: `PageRecord`, `Outcome`, `Origin`, `RunInfo`, JSON. `output.py`: `OutputDir` (slugs, `write_page` with frontmatter that omits missing fields, `write_manifest` atomic after each page). `summary.py`: `summary(report)` (04's order, collapsing, cap, totals line).
- `exit_code.py`: `PARTIAL = 3`, `exit_code_for(records)`; interruption exits 2 with the manifest written.
- `cli.py`: the `page` subcommand, `--out-dir`, `--help` epilog with the diagnostic codes, exit codes and output format. `crawl` is not wired yet.
- Tests through the `harvest` seam with `FakeFetcher` and `tmp_path`; `cli` tier for the CLI.

Flags and environment variables beyond 04's are out of scope.

## Answer

Resolved on 2026-12-16, AFK, test-first through the `harvest` seam with `FakeFetcher` and `tmp_path`, and the `cli` tier for the CLI (`/tdd`, `/codebase-design`), then reviewed with `/code-review` (standards and spec axes) and fixed. Nothing in a `## Answer` or in ADR 0001 was reopened; the choices the ticket left open are listed below with the reason for each. Versions: httpx 0.29.0, lxml 6.2.1, markdownify 1.2.4, pytest-httpserver 1.2.1, ruff 0.17.6 (`uv.lock`). Commits: `0b5c568` (decode), `c80f7aa` (the slice), `3eaa2d6` (both reviews' fixes).

### What the package has now

- **`decode.py`**: `decode(body, content_type) -> str`, the bench's `_encoding` rule moved into `src/` (header charset, else a `<meta charset>` in the first 1024 bytes, else UTF-8; an unknown label skipped; undecodable bytes → U+FFFD). It takes the whole `Content-Type` so that slice 35 adds the text rule (no prescan, BOM) inside it, picked by media type. `bench/corpus.py` calls it, and its rule tests moved to `tests/test_decode.py`.
- **`harvest.py`**:
  - `HarvestRequest(urls, out_dir)`, validated on construction: no URL, or a URL `fetch.url_problem` refuses, raises `InvalidRequestError`, so the CLI exits 2 before any I/O.
  - `HarvestReport(records, run, manifest)`, where `manifest` is the path of `manifest.json` (the summary's last line needs it).
  - `harvest(request, *, fetcher, renderer)`: creates `OutputDir`, writes the manifest once before the first fetch and again after each page, over a `Frontier`. Per page: fetch → `gate` → `_extract` (decode → `parse` → `DEFAULT_EXTRACTOR`) → `write_page`. `_extract` is the single place where slice 35 adds the branch by media type. `renderer` is typed `None` and unused until 29.
  - Outcomes: a `FetchError` is `failed` with its diagnostic and `final_url`/`http_status` `null`; a gate diagnostic is `skipped` when it is `unsupported_content_type` (`SKIPPING_CODES`), `failed` otherwise, keeping the response's status and `final_url`; `no_content` from the extraction is `failed`; the rest is `harvested`.
- **`crawl.py`**: `Frontier(requested)` and `QueuedUrl(url, origin)`: first in, first out, an exact duplicate once. No normalisation, scope or discovery (31).
- **`fetch.py`** gained `url_problem(url) -> str | None`: http/https, a host, a port up to 65535, and whatever `httpx.URL` rejects (control characters, bad ports, bad IDNA hosts).
- **`manifest.py`**: `Outcome`, `Origin` (the contract's four values), `PageRecord`, `RunInfo(webharvest_version, command, started_at)`, `manifest_json` (`{"run": {…}, "pages": [records]}`, records in 04's key order) and `timestamp` (UTC, `2026-12-16T09:30:00Z`).
- **`output.py`**: `OutputDir(path)` (creates it with its parents), `write_page(frontmatter, markdown) -> file name`, `write_manifest(records, run)`, `slug(url)`, `Frontmatter` and `OutputDirError`. Every file is written to `.<name>.tmp` beside its target and renamed over it.
- **`summary.py`**: `summary(report)` and `MAX_PAGE_LINES = 50`.
- **`exit_code.py`**: `ExitCode.PARTIAL = 3` and `exit_code_for(records)`.
- **`extract.py`**: `Extraction.diagnostics`; `extract` reports `no_content` when the final Markdown is empty or whitespace.
- **`cli.py`**: `webharvest page URL… --out-dir DIR [--log-level LEVEL]`. `--log-level` moved into a parent parser, after the command (01 D6, 04). `HttpxFetcher` in a `with` block. Exit 2 for a configuration error, an invalid URL, an `OutputDirError`, an interruption and any unexpected exception (traceback on stderr). The epilog of `webharvest --help` and `webharvest page --help` documents the configuration, the output directory, the manifest fields, the frontmatter, the summary, the diagnostics `page` can report and the four exit codes. `crawl` is not wired.
- **Tests**: `tests/test_harvest.py` (integration, 32), `test_output.py` (integration, 16), `test_decode.py` (unit, 12), `test_summary.py` (unit, 9), `test_exit_code.py` (unit, 12), `test_cli.py` (cli, 25, pages served by `pytest-httpserver`), plus `no_content` in `test_extract.py`. `FakeFetcher.interrupt(url)` and `FakeConverter.fail(message)`, with their promises in `test_fakes.py`.

### Choices the ticket left open

1. **Decoding is a module of its own, `decode.py`**, not in ADR 0001's module map. It is a stage of `harvest` and the bench, it is pure, and it belongs to neither `fetch.py` (the httpx adapter) nor `dom.py` (text pages never reach it, 34 decision 9). This extends the map; it reverses nothing in it.
2. **`url_problem` lives in `fetch.py` and parses with `httpx.URL`.** A first version in `crawl.py` used `urllib.parse`; the spec review found that `http://xn--/` passed it and then escaped `HttpxFetcher` as an `idna.IDNAError` traceback with exit 1. Parsing with the fetcher's own parser makes "valid here" equal "no malformed-URL error in a fetch". `host` must be read inside the `try`: httpx decodes it lazily, and that is where idna raises. The port limit is checked by hand, because `httpx.URL` accepts `:99999`. Ticket 31 filters discovered URLs with the same function.
3. **No `command` field in `HarvestRequest` yet.** The ADR says the request carries `page` or `crawl`; with one command it would be a one-value field, so `harvest.COMMAND = "page"` stamps `RunInfo` until 31 adds the field.
4. **Without a response, `final_url` is `null`** like `http_status`: nothing answered. A gated response keeps both (23's note).
5. **A `ConversionError` is `failed` with `no_content`**, the converter's message in `detail`. The closed list has no better code, adding one is a contract change, and the agent's action is the same (the page gave no Markdown). The run goes on.
6. **`no_content` comes from `extract` for now**, as a check on the final Markdown, so that the `Extraction` carries the diagnostic the ADR gives it. Ticket 28's `LossDetector` takes the check over (its docstring says so).
7. **The `Frontier` drops exact duplicates**, so `page A A` fetches once and writes one record: the manifest has "one record per URL". Normalising (`#fragment`, case, trailing slash) is 31's.
8. **The manifest is written before the first fetch**: it proves `DIR` writable before any network work, and an interruption at any point leaves a valid `manifest.json`. `OutputDir` raises `OutputDirError`, which the CLI maps to 2.
9. **Files are written to a temporary name and renamed**, the manifest and the pages alike. `tempfile.NamedTemporaryFile` was tried first and gave `0600` files (spec review); a plain `.<name>.tmp` opened as any file gets the umask's permissions, and it is removed when a write fails or is interrupted. One writer per `DIR` is assumed.
10. **Slugs**: `slug(final_url)` is the host, path and query in lower case, every run of characters other than `a-z0-9.` as one `-`, cut at 100 characters, `page` if nothing is left; a slug already used in the run gets `-2`, `-3`…. From the final URL, because that is the content's address. Percent-encoded and non-ASCII paths read badly (`caf-c3-a9`), and a path wholly in non-Latin script reduces to the host plus a number. A rerun into the same `DIR` overwrites the same names; files of an earlier run stay until removed, and the manifest says which belong to this one.
11. **Frontmatter**: written by hand, every string as a JSON string, which YAML reads as a double-quoted scalar (pyyaml is a bench dependency only). Tested by parsing it back with `yaml.safe_load`, with `: `, `#`, quotes and non-ASCII. `Frontmatter` already has `title`, `author`, `date_published`, `date_modified` and `language` as `None`, so that "a field not found is omitted" is tested now and ticket 26 only fills them.
12. **`fetched_at` and `started_at` come from `datetime.now(UTC)` inside `harvest`**, without an injected clock: the seam keeps the ADR's signature, and the tests check the values fall between two readings.
13. **Summary**:
    - Line: `<outcome padded to 9>  [<file>  ]<url>[  <code> (<detail>); …]`. Every diagnostic shows its detail, cut at 60 characters with `…`, because a code alone (`connection_error`) rarely tells the agent enough.
    - **Only discovered URLs collapse** (`skipped    12 discovered URLs  max_pages_reached (…)`). Requested URLs keep their own line, because the agent named each one and 04 keeps them first under the cap. This narrows 04's "same-reason skips collapse to one line", and `--help` says so. In `page` nothing collapses.
    - The cap keeps failed lines, then requested ones, then the rest in manifest order, and prints them in 04's order. When it cuts, a line `… N more pages in the manifest` precedes the totals.
    - Totals: `1 harvested, 3 failed, 0 skipped. Manifest: DIR/manifest.json`.
14. **`--help` documents the diagnostics `page` can report today**, not the whole closed list: a code whose feature does not exist (`rendered`, `wayback`…) would describe a flag the agent cannot find. Each slice adds its codes, and the test lists them.
15. **An internal error exits 2.** 04 puts "internal error" under `ANOMALY`, but an uncaught exception exits 1, which reads as `BUSINESS_ERROR`. The CLI now catches any other `Exception` after the known ones, prints its traceback and `webharvest: error: internal error, a bug in webharvest: …`, and exits 2. `python-code-guidelines.md` says so.
16. **Interruption**: `KeyboardInterrupt` propagates out of `harvest`; the CLI prints `interrupted; DIR/manifest.json holds the pages done`, or `interrupted before any page was harvested` when no manifest exists yet, and exits 2. The run block has no "interrupted" or "finished" field; 04's record shape does not ask for one.
17. **`--log-level` moved after the command** (`webharvest page --log-level debug …`), as 01 D6 and 04 decided for shared options. `webharvest --log-level debug` without a command is now a usage error. Nothing was released.
18. **Testing a converter failure**: lxml truncates nesting past 254 levels (see Verification), so `Markdownify` did not reach its `RecursionError` through `parse` in the probe (254 levels convert), and `harvest` takes no extractor. The test replaces `webharvest.harvest.DEFAULT_EXTRACTOR` with `monkeypatch` (not a port) by one built from `FakeConverter.fail`. `testing.md` records the pattern.

### Verification

- **TDD**: each behaviour went red first, except a few `harvest` branches written ahead of their test in the first pass (fetch failure, gate outcomes, duplicates); their tests were written right after and checked against the code.
- **Suite**: `./scripts/test.sh` 409 passed, coverage of `src/webharvest` 100 % (679 statements). The gate went from 94 % to 96 %. `./scripts/lint.sh --all` is clean.
- **`bench verify`**: "results.json is up to date" after the decode move, after the slice and after the review fixes.
- **URLs httpx rejects, probed** (httpx 0.29.0, script in the session scratchpad): `http://[::1/` and `:abc` → `InvalidURL: Invalid port`; a tab or newline → `InvalidURL: Invalid non-printable ASCII character`; `http://xn--/` and `http://xn--a.com/` → `idna.IDNAError`, raised by `URL.host`, not by `URL(…)`; `:99999`, `http://` and `ftp://` are accepted by `httpx.URL`. `webharvest page http://xn--/ --out-dir …` now exits 2 with `invalid URL 'http://xn--/': Malformed A-label, no Punycode eligible content found`.
- **lxml's depth limit, probed**: nested `<div>`s up to 250 levels keep their text; from 255 the tree stops at 254 levels and the text is lost, so the page ends `no_content` (the same with `span`, `b`, `blockquote`, `ul>li`).
- **Live probes, one request each, not in the suite** (`webharvest page` with the four corpus URLs of 23's probe): `control-postgresql-pg-dump` harvested (`main(body)+markdownify 1.2.4`, 49 KB), `idera-sqlcomparison-404` `http_error (Not Found)`, `quest-toad-product-waf` `challenge (AWS WAF (x-amzn-waf-action: challenge))`, `pgkit-dns` `dns_error`; exit 3, the summary in 04's order. After the review fixes the files came out `-rw-rw-r--` under the session's umask.
- **Interruption, probed**: `SIGINT` sent with `subprocess` to `webharvest page http://10.255.255.1/` (a connect that hangs): exit 2, the message, and a `manifest.json` with `"pages": []`. With a harvested page first, the manifest held it. (A `&` job in a non-interactive shell ignores `SIGINT`, so that probe needs `subprocess`.)
- **Review** (`/code-review` of `0b5c568..c80f7aa`, two parallel sub-agents). Applied in `3eaa2d6`:
  - `url_problem` with httpx's parser, in `fetch.py` (spec; standards flagged `crawl.py` as the wrong home);
  - internal errors exit 2 (spec);
  - umask permissions and no stray temporary file (spec);
  - the interruption message when no manifest exists yet (spec);
  - `page --help` documents the configuration (spec);
  - `summary.py`: `_Section` and `_Keep` instead of magic integers, the collapsed line's priority from the same rule, no `_reason` middle man, `_diagnostic_text`;
  - `SKIPPING_CODES` a `frozenset`; no `_PAGE_EPILOG` alias; `decode`'s docstring says which rule exists today;
  - `cli.md`: the `ANOMALY` row, and `--out-dir` as 04's exception to the positional rule.

  Not applied, with the reason:
  - the `extractor` label of a `ConversionError` extraction is the converter's alone: it never reaches a file;
  - `url`/`final_url`/`http_status` appear in both `PageRecord` and `Frontmatter`: they are two contract shapes with different fields and nullability;
  - collapsing requested skips: choice 13;
  - `skills/webharvest/SKILL.md` still says "do not use yet": the skill is not in this ticket's scope (see below).

### For later tickets

- **35 (text pages):**
  - Add the text rule inside `decode` (it already receives the whole `Content-Type`).
  - Branch in `harvest._extract` by `response.media_type`, returning an `Extraction` from `passthrough`; the `no_content` and write path after it is shared.
  - `Frontmatter.title` is ready for the text page's title.
- **26 (metadata):** fill `Frontmatter`'s five metadata fields in `harvest._frontmatter` from the `Extraction`; the writer already omits `None`.
- **27 (images):** `OutputDir` has no `image_sink` yet; `slug` and `_unique_slug` give the `<slug>` the images folder must share, so `write_page` (or a step before it) must reserve the slug before the images are written.
- **28 (loss detector):** move `extract._no_content` into `LossDetector.check`. A page nested past 254 levels loses its text in `parse`, before any stage: the detector cannot see that loss, since its input is already truncated.
- **29 (render):** widen `renderer: None` to `Renderer | None`; the CLI passes `None` today.
- **31 (crawl):** add `command` to `HarvestRequest` and `RunInfo`; give `Frontier` an `add(urls, origin)` (`_add` exists), normalisation and scope; filter discovered URLs with `fetch.url_problem`. The summary's collapsing and cap are tested for discovered URLs already.
- **20 (access options):** the CLI builds `HttpxFetcher()` without arguments.
- **Skill:** `skills/webharvest/SKILL.md` still says "Pending the output contract; do not use yet", and `page` now works. Which ticket updates it before the consumers migrate is a question for the human.

### Changes the ticket did not ask for

- `decode.py` as a new module, and the bench's `Snapshot.charset` became `content_type`.
- `bench/README.md` says the bench decodes with `webharvest.decode`.
- `fetch.url_problem`, in `fetch.py`.
- `Extraction.diagnostics` and `no_content` in `extract`.
- `ConversionError` → `failed` with `no_content`.
- The `Frontier` drops exact duplicate URLs.
- The summary's `… N more pages in the manifest` line; only discovered URLs collapse.
- An unexpected exception exits 2 with its traceback; `python-code-guidelines.md` says so.
- `--log-level` moved after the command.
- `FakeFetcher.interrupt` and `FakeConverter.fail`, tested in `test_fakes.py`.
- `docs/contributors/cli.md`: subcommands and shared options, `--out-dir`'s exception, the `PARTIAL` row and the wider `ANOMALY` row, `--help` as the owner of the output format.
- `docs/contributors/testing.md`: what `cli` tests serve, and testing through `harvest` (with the `DEFAULT_EXTRACTOR` swap).
- The coverage gate in `scripts/test.sh` went from 94 % to 96 %.

## Comments

**2026-12-16, input from [Plain-text and Markdown responses](34-plain-text-markdown.md).** No scope added to 24: text pages are [slice 35](35-text-pages.md), blocked by this one. Two things 24 builds will be reused there, so keep them shaped for it: the decoding stage (35 calls it for text without the `<meta>` prescan and with BOM detection), and the `harvest` step after the gate (35 adds a branch by `media_type` before `parse`). The gate stays as 23 left it until 35.

**2026-12-16, second `/code-review` of these commits (from `73201a5`), fixes the human asked for, folded into the review-fixes commit.**

- **`Frontmatter` takes the page's `PageRecord`** (`page`) instead of repeating `url`, `final_url`, `http_status` and the diagnostic codes, and lists its fields in the contract's order with `entries()`. This reverses "Not applied: `url`/`final_url`/`http_status` appear in both" above, by the human's decision. The file is unchanged.
- **`output.manifest_path(directory)`** is the one place that names `manifest.json`; the CLI's interruption message uses it.
- **Summary names:** `_page_line`, `_page_row` and `_format_row` replace `_line`, `_text` and `_row`, and `_CapPriority` replaces `_Keep`.
- **The frontmatter's lists** write non-ASCII the same way as its scalars do (`_yaml_value` recurses).
- **SIGTERM** now interrupts like Ctrl+C: exit 2, the message, and the manifest kept. Before, it exited 143 with no message. `cli._terminate_interrupts` installs the handler only while harvesting. `tests/test_cli_signals.py` (`integration`) sends SIGINT and SIGTERM to a real `webharvest` process, and `--help` names both signals.
- **Decoding follows the WHATWG Encoding standard**, through `webencodings` 0.6.1, a new runtime dependency the human chose over a hand-written table.
  - A byte order mark wins and is removed.
  - Labels mean what a browser takes them to mean: `iso-8859-1`, `latin1` and `us-ascii` are windows-1252, and `latin-1` is unknown.
  - A label outside the standard is unknown and falls back. Before, `base64` and `rot13` made the run end with a `LookupError` traceback, and `utf-7` and EBCDIC were accepted.
  - A `<meta>` declaring UTF-16 means UTF-8, and `x-user-defined` means windows-1252.
  - `bench run` re-baselined: only `xsql-helpstudio-iframe` × `readability-turndown@static` moved (39 → 0 characters, 0/0 assertions). The 39 characters were `\ufeff xSQL Comparison Bundle for SQL Server`: the page's BOM, read as text before the doctype, plus the title.
- **Exit codes:** `--help` is their only owner. The table in `docs/contributors/cli.md` and the comments in `exit_code.py` now point to it.
- The rest of the review went to [ticket 37](37-code-docs-coherence.md), which blocks 25.
