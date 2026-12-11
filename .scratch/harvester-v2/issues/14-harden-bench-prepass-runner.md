# Harden the bench pre-pass and runner

Type: task (AFK after the decisions below)
Status: resolved
Blocked by: 16
Label: wayfinder:task

## Question

The code review of the benchmark commits (`6d1d13e..d055a78`, 2026-12-11) found DOM pre-pass bugs that can inject false markers or delete content, and runner and adapter gaps that can abort a whole run or make `bench verify` flaky. Fix them. The pre-pass is the prototype v2 will port into `src/webharvest/` (map: "DOM pre-pass is part of v2"), so its rules should be right before the port.

Read first: `.scratch/harvester-v2/map.md`, [Run the extractor benchmark](05-run-benchmark.md), `bench/README.md`, `docs/contributors/python-code-guidelines.md` (error translation at adapter boundaries, specific exceptions), and the answer of [Should `bench/` have unit tests?](16-bench-unit-tests.md) for how to test.

**Every finding below is a review claim, not a verified fact.** Reproduce each one (failing test, or a short probe if ticket 16 says no test) before fixing it; drop any that does not reproduce and say so in the Answer. Line numbers are as of commit `d055a78`.

### Pre-pass findings (change numbers) — `bench/prepass.py`

1. **False ✗ on unrelated empty elements** (`NO_CLASS`, line 21; `_class_markers`, ~73-84). Any empty `td/th/span/i` with a class containing a `no-` segment gets ✗: `<span class="no-print">`, `<td class="no-border">`. Same risk in `YES_CLASS` (e.g. `check-in`?). Tighten the class vocabulary (whole-name match, an icon-ish context such as `i`, `[class*=icon]`, `fa-`, or a known list) and test with negatives.
2. **`[role=img][aria-label]` replaced wholesale** (`_icons_to_text`, ~58-66). A `<figure role="img" aria-label="…">` wrapping an `<img>` loses the image, which can break `images` assertions. Only replace elements with no content-bearing descendants (no `img`, no text), or keep the children and add the label.
3. **A DOCTYPE the page never had** (`prepass`, line 38). The review reports that lxml yields an HTML 4.0 Transitional DOCTYPE for pages without one, which may switch DOM-based extractors to quirks mode. Emit the original doctype only if the source had one (check the source string, not `docinfo`).
4. **Lazy images with a placeholder `src` are skipped** (`_lazy_images`, ~87-93). The common pattern is `src="data:image/gif;base64,…"` (1×1) plus `data-src`. Prefer the lazy attribute when `src` is missing or a `data:` URI. Also consider `srcset`/`data-srcset` only if a corpus case needs it.

### Runner and adapter findings (robustness, no expected number change)

5. **Empty HTML aborts the run.** `lxml_html.document_fromstring` raises `ParserError` on empty input (`prepass.py:29`, `extractors/rust.py:22`), which escapes `run_one` (it only catches `ExtractorError`) and kills `pool.map`. Latent: every current snapshot is ≥ 1.7 KB, but an AWS WAF 202 challenge body can be empty.
6. **Adapter errors not translated.** `json.loads(...)` and `output["…"]` in `extractors/node.py:45-49` and `extractors/python_libs.py:89-94` raise `JSONDecodeError`/`KeyError` on unreadable output; `model.py` promises `ExtractorError` covers it. Translate at the adapter boundary.
7. **`except Exception` in `_library_errors`** (`extractors/python_libs.py:41`). Against "Catch Specific Exceptions"; it also records bench bugs (a wrong option key) as committed `error` rows. Catch what each library actually raises, let programming errors crash.
8. **Charset parsing** (`corpus.py:73`). `charset="UTF-8"` keeps the quotes → `LookupError`; `<meta charset>` in the page is never read, so pages whose header lacks a charset decode as UTF-8. Latent (no non-UTF-8 snapshot today). Strip quotes/params; fall back to the meta charset; decode errors become a skip or `error`, not a crash.
9. **`bench verify` determinism.** `TIMEOUT_S = 120` (`extractors/_subprocess.py:10`) under `--jobs` load can turn a result into `error` and make `verify` fail spuriously. Consider recording timeouts distinctly or retrying once, and document the policy in `bench/README.md`.
10. **Not fully offline.** `harvest_web`/`trafilatura-2.3.1` run `uv run --isolated --with trafilatura==2.3.1`, which needs the package index on a cold uv cache, while `verify` is described as offline. Either pre-warm in `bench/install.sh` and say so, or run with `--offline` and give a clear error.
11. **Late crash on a missing tool.** `version()` (`extractors/node.py:17-41`, `extractors/rust.py:44`) runs when the results document is built, after the whole run. Check tool presence up front (or make `version()` failures readable) so a missing tool fails fast.
12. **Report p90 off by one** (`report.py:303`, `int(0.9 * n)`): with n = 10 it reports the maximum. Use a nearest-rank or `statistics.quantiles` definition and state it in the table header.
13. **`--live` silently ignored with `--case`/`--config`** (`__main__.py`, `command_run`: a filtered run writes nothing, so the ceiling never runs). Reject the combination, or run the ceiling on the filtered cases and print it.

### Smells (judgement calls; fix where it makes the code clearer)

- **Duplicated tail** of `run_one` and `run_live` (`runner.py`: write Markdown, score, digest, build `Outcome`). Extract one helper.
- **`{k: v … if k != "seconds"}`** appears in `runner.results_document` and `__main__._ceilings`. One helper.
- **Config ids re-parsed in `report.py`** (lines 177, 195, 200, 328: `replace("@", "+pp@")`, `endswith("@rendered")`, `removesuffix`) although `results.json` already stores each config's `prepass` and `input`. Read the fields.
- **Status strings** `"ok"`, `"error"`, `"skipped"` scattered across `runner`, `report`, `__main__` (`"skipped"` in 6 places). One `StrEnum` or constants, like `PASS`/`FAIL`/`NOT_APPLICABLE` in the scorer.
- **Node package versions** are listed in `extractors/node.py` and `node/extract.mjs`; `extract.mjs` emits a `version` nobody reads. Keep one source.
- **`Extractor.family` docstring** (`model.py:48`) lists four families; `derived` is a fifth.

### Decisions for the human (ask at the start of the session)

- **`@rendered` without the pre-pass.** Ticket 05 asked to score "each local config with and without" the pre-pass; the three `@rendered` configs (`configs.py:60`) run with it only, so the rendered gain mixes two effects. Agent's recommendation: add the three `@rendered` configs without pre-pass (cheap: 6 HAR cases).
- **The research 02 smoke fixture.** Ticket 05 said "Start from the synthetic smoke fixtures in `../research/assets/`" and the Answer claims the pre-pass "restores all four checkmark cells for every extractor except trafilatura", but no code or test uses the fixture, so the claim is not reproducible. Options: add it as a corpus case with a hand-reduced fixture under `tests/fixtures/` (committed fixtures must be minimal, hand-reduced HTML, per `corpus/README.md`); add a pre-pass test on it; or record the claim as unverified in ticket 15. Agent's recommendation: a pre-pass test on a reduced copy.

## Done when

- Each finding is fixed (or dropped as not reproducible) with tests per ticket 16's rule; `./scripts/format.sh --quiet`, `./scripts/lint.sh` and `./scripts/test.sh` pass.
- `bench/README.md` is updated where behaviour changed (timeouts, offline requirements, new configs). Parameters stay in their owner (e.g. Jina's delay lives in `extractors/remote.py`; the README explains the idea and links there).
- Targeted checks only: `uv run python -m bench run --case ID --config ID`. **Do not regenerate `bench/results/` or `RESULTS.md` here** (ticket [15](15-regenerate-bench-results.md)).
- The Answer lists, per finding, fixed / dropped, and which cases or configs are expected to change score, as input for ticket 15.
- Commits `fix(bench): …` / `refactor(bench): …`, grouped as pre-pass, runner, smells.

## Out of scope

Scorer issues ([Fix the bench scorer](13-fix-bench-scorer.md)); the write-up's numbers (ticket 15); porting the pre-pass into `src/webharvest/` (an implementation slice after [Design the package seams](12-package-seams.md)).

## Answer

Done on 2026-12-11. Tests per [ticket 16](16-bench-unit-tests.md)'s bar, at seams agreed with the human before the first test:

- `prepass()`: `tests/test_bench_prepass.py`;
- `scope()`: `tests/test_bench_rust.py`;
- `run_one()` with a fake extractor and a `tmp_path` snapshot root: `tests/test_bench_runner.py`, `integration`;
- `parse_output()` / `parse_job_output()`: `tests/test_bench_node.py`, `tests/test_bench_python_libs.py`;
- `load_page()` on a `tmp_path` snapshot: `tests/test_bench_corpus.py`, `integration`, instead of the pure helper ticket 16's table suggested;
- `p90()`: `tests/test_bench_report.py`.

Every red test below failed before its fix. The probes are throwaway scripts in the session scratchpad, not committed.

**Decisions taken with the human:**

- **`@rendered` without the pre-pass:** added. `scope-htmd@rendered`, `mdream-minimal@rendered` and `defuddle@rendered` are in `bench/configs.py`, before the `+pp@rendered` ones.
- **Research 02 smoke fixture:** a pre-pass test plus a probe. `TestSmokeFixture` holds the fixture's support matrix inline; the fixture is ours, synthetic. Result of the probe below.
- **Finding 1's rule:**
  - `td`/`th`: a whole class equal to a marker word.
  - `span`/`i`: an icon-font class (`icon`, `fa`, `glyphicon` or `bi` prefix) with the word as a segment after the prefix.
  - Never inside a `<button>`.
  - A negative word wins.
  - The words are research 02's, plus `minus`, `unchecked`, `times` and `xmark`. `xmark` is the one new word: it came with Font Awesome's `fa-circle-xmark`, given as an example when the rule was agreed.
- **Finding 2's rule:** a `[role=img][aria-label]` holding an `<img>` or text is left untouched.
- **Finding 8's rule:** decode like a browser, minus BOM sniffing.
  - Order: the header's charset (any case, quotes and parameters stripped), else `<meta charset>` or `http-equiv` in the first 1024 bytes, else UTF-8.
  - An unknown label is skipped, and undecodable bytes are replaced.
  - Never a skip or an `error`.
- **Finding 9:** keep `TIMEOUT_S = 120`, with no retry and no new status; the policy is documented in `bench/README.md`.
- **Finding 10:** the pinned trafilatura runs with `uv run --offline`, and `bench/install.sh` puts it in uv's cache.
- **The crash found on the way** goes to a new ticket, [17](17-bench-lxml-thread-crash.md).

**Findings.**

| # | Outcome | Reproduction | Fix |
| - | ------- | ------------ | --- |
| 1 | fixed | red: `span.no-print`, `span.check-in`, `i.tick-label`, `span.icon-wrapper.no`, `td.no-border` all got a marker. Corpus probe: Devart ordering's `rendered.html` quantity button (`<button aria-label="Quantity minus"><span class="icon icon-minus-dark">`) got ✗ | rule above; positives for `fa-check-circle`, `fa-circle-xmark`, `icon-no-check` (✗) and `td.unchecked` |
| 2 | fixed | red: `<figure role=img aria-label><img>` lost its image; `<div role=img aria-label>4 of 5 stars</div>` lost its text | XPath `[not(.//img)][not(normalize-space())]` |
| 3 | fixed | red: a page without a doctype came out with `HTML 4.0 Transitional` | the doctype is kept only if the source starts with one (after a BOM, XML declaration or comments); tests for HTML5, XHTML 1.0 Strict and BOM + doctype |
| 4 | fixed | red: `src="data:image/gif;base64,…"` + `data-src` kept the placeholder | lazy attribute over none or a `data:` `src`; negative: an inline `data:` image without a lazy attribute stays. `srcset`: no corpus page has an `img` with only `srcset`/`data-srcset`, so it was not added |
| 5 | fixed | red: `prepass("")`, `prepass(" \n\t")`, `scope("")` raised `ParserError: Document is empty` | `ParserError` caught: `prepass` returns its input, `scope` returns `""`. Integration test: `run_one` with the pre-pass on an empty snapshot gives `ok`, 0 chars, `no_content_from` passes |
| 6 | fixed | red: `""`, `not json`, `[]` and a missing key raised `JSONDecodeError`, `TypeError` (on `[]`) and `KeyError` in both adapters | parsing pulled out into `parse_output()` (node) and `parse_job_output()` (pinned trafilatura), over `read_json_object()` in `_subprocess.py`: `ExtractorError("unreadable output: …")` |
| 7 | fixed | probe below | `_library_errors(tool, *errors)` catches only `Unparseable` and `html_to_markdown.ConversionError` (readability-lxml/xberg) and `MarkItDownException` (markitdown). In-process trafilatura is not wrapped: it reports a failed extraction by returning `None`, and its `ValueError`s are internal or configuration (bench) errors |
| 8 | fixed, partly dropped | red: `charset='iso-8859-1'; boundary=x` and an unknown label raised `LookupError`; `Charset=` (capital) and `<meta charset>` were ignored. **Dropped:** `charset="UTF-8"` with quotes alone does not fail, because Python's codec lookup tolerates the quotes | rule above, in `bench/corpus.py` (`_encoding`) |
| 9 | fixed (policy) | probe below: no timeout risk today | `bench/README.md` "Timeouts" |
| 10 | fixed | probe below | `--offline` + `Trafilatura.install()` + `PINNED` in `bench/configs.py` (one source for the version), called by `bench/install.sh` |
| 11 | fixed | probe below | `version()` of the Node tools raises `ExtractorError` for a missing package; `__main__._check_tools()` runs before `run`/`verify` and exits with `<config>: <tool> not installed/not found: run bench/install.sh` |
| 12 | fixed | red: n = 10 gave the maximum, n = 20 the 19th value | `report.p90()`, nearest rank in integers; header `p90 (nearest rank)` |
| 13 | fixed | probe below | `run --live` with `--case`/`--config` exits 1 with a message. Also, an unknown `--case` id now exits like an unknown `--config` id (before: it ran nothing and exited 0) |

**Probes** (commands as run; results as observed):

- **Finding 5, every static config on an empty page** (`extract()` on `Page(html="")`, with the pre-pass for `+pp`): every config is `ok` with 0 chars, except `readability-lxml-xberg` and `+pp`, which record `ExtractorError: readability-lxml/xberg: Unparseable: Document is empty`. That is a result, not an abort.
- **Finding 7** (`probe7.py`, `mock.patch` of library calls):

  | Case | Before | After |
  | ---- | ------ | ----- |
  | `TypeError` from trafilatura, readability or markitdown (a bench bug: wrong keyword) | recorded as an `error` row | crashes the run |
  | `Unparseable`, `ConversionError`, `FileConversionException` | `error` row | `error` row |

  The committed `results.json` has no `error` row. The old catch-all therefore caught nothing on any case, and narrowing it changes no result.
- **Finding 9:** the slowest extraction in the committed `timings.json` (`jobs` 8) is 2.26 s (`readability-turndown+pp`), about 50× under `TIMEOUT_S`. A cold-cache install of trafilatura 2.3.1 takes 1.1 s.
- **Finding 10**, `--case control-postgresql-pg-dump --config harvest_web@static`, before the fix: `uv run --offline … --with trafilatura==2.3.1` with an empty `UV_CACHE_DIR` fails ("not found in the cache … network was disabled"), so without `--offline` the first run downloads. After:

  | Cache | Result |
  | ----- | ------ |
  | warm | `3/3` |
  | empty | `error  trafilatura==2.3.1 is not in uv's cache: run bench/install.sh` |
  | empty, after `install()` | `3/3`, offline |

- **Finding 11** (`probe11.py`: `main(["verify"])` with `HTMD` or `NODE_DIR` patched to a missing path):
  - before: tracebacks after the run, `ExtractorError: /nonexistent/htmd not found` and `FileNotFoundError: …/defuddle/package.json`;
  - after: `SystemExit` before the run, `scope-htmd@static: /nonexistent/htmd not found: run bench/install.sh` and `defuddle@static: defuddle not installed: run bench/install.sh`.
- **Finding 13:** `bench run --live --case control-postgresql-pg-dump --config harvest_web@static`:
  - before: scored the case, wrote nothing, exit 0, `ceilings.json` untouched;
  - after: `--live runs the ceiling on every case: leave out --case and --config`, exit 1.
- **Smoke fixture** (`smoke_probe.py`: every static config on `research/assets/02-smoke-fixture.html`, read with `bench.rows.read_row`, columns Diff/Apply/Lint/Drift).
  - **Without the pre-pass,** the PostgreSQL row reads:
    - `no/no/no/no` for trafilatura (all four configs);
    - `no/yes/no/no` for the rest;
    - `yes/yes/no/no` for readability-lxml-xberg.
  - **With it:** `yes/yes/yes/yes` for every extractor except trafilatura and trafilatura-recall, which read `yes/no/yes/yes`: they drop the `<img alt="Yes">` cell.
  - MySQL reads `yes/no/no/no` everywhere.
  - **Ticket 05's claim holds.**

**Smells**, all fixed:

- one `_outcome()` helper for the tail of `run_one` and `run_live`;
- `Outcome.record()` instead of the two `seconds`-dropping comprehensions;
- `report.py` pairs configs by the `extractor`, `prepass` and `input` fields of `results.json` (`_variant()`), no longer by parsing the id;
- a `Status` `StrEnum` in `bench/model.py`, used by `runner`, `report` and `__main__`;
- `extract.mjs` no longer emits the `version` nobody read (`node.py` reads the installed `package.json`);
- `Extractor.family` lists `derived`.

Checked with `refactor_baseline.py`, which writes to the scratchpad only, before and after:

- `RESULTS.md` rendered from the committed JSON;
- a `results_document` of all configs on 5 cases (including `skipped` ones);
- `run_live` with a fake service (including an `error`).

All three were byte-identical.

**Found on the way:** an intermittent native crash in lxml under the thread pool (`munmap_chunk(): invalid pointer`, `double free or corruption`), 2 in 49 filtered runs. Not attributable to this ticket's changes (0 in 30 at `f33cf52`). Moved to [ticket 17](17-bench-lxml-thread-crash.md).

**Score changes, as input for [ticket 15](15-regenerate-bench-results.md).** These come from targeted runs only (`uv run python -m bench run --case ID --config ID`); the full benchmark was not run. The affected cases were found by a probe over every `page.html` and `rendered.html` in `corpus/snapshots/` for each pattern:

| Pattern | Pages in the corpus |
| ------- | ------------------- |
| marker classes | ApexSQL (`td.checked` ×160), Redgate SQL Compare static and rendered (`icon--tick` ×66, `icon--minus` ×6), and the Devart ordering button |
| `role=img` with content | none |
| `data:` `src` with a lazy attribute | none: Enterprise Craftsmanship has 3 inline `data:` images, not lazy |
| no doctype | none: xsql has one after a BOM |

The new rule marks exactly the same corpus elements as the old one, minus the Devart button.

- **Pre-pass (1–5):** the 12 `+pp` configs on ApexSQL, Redgate SQL Compare, Devart ordering, Enterprise Craftsmanship and xsql have the same scores and failure details before and after. The extracted Markdown changes in one file only: `scope-htmd+pp@rendered` on `devart-sql-schemacompare-ordering` loses the false `Add licenses ✗`, with no score change. **No number moves.**
- **Findings 6–13 and smells:** no score change. Charset: 37/37 static pages decode as before. p90: no value changes in the committed `timings.json` (n = 37 and 6 give the same index both ways); only the column header changes.
- **New configs:** results on the 6 HAR cases. They take codes in the middle of the config list, so the C-codes from `+pp@rendered` onwards shift.

  | Extractor | `@static` | `@rendered` | `+pp@static` | `+pp@rendered` |
  | --------- | --------- | ----------- | ------------ | -------------- |
  | scope-htmd | 13/21 | 18/21 | 16/21 | 21/21 |
  | mdream-minimal | 13/21 | 17/21 | 16/21 | 20/21 |
  | defuddle | 14/23 | 18/23 | 18/23 | 21/23 |

  The rendered DOM adds +4 or +5 (Devart ordering, Redgate pricing, PlanetScale for defuddle). The pre-pass adds +3 on both inputs (Redgate SQL Compare's CSS ticks), +4 for static defuddle (PlanetScale too). The effects add up, so ticket 05's "rendered lifts 16/21 to 21/21" is rendered +5 on top of the pre-pass. The `+pp@rendered` scores equal the committed ones.
- `bench verify` keeps failing until ticket 15 regenerates: three new configs here, plus the `n/a` changes from ticket 13. The "Pre-pass effect" and "Headless input" sections of `RESULTS.md` will gain the three new rows with no report code change (checked by rendering a results document that holds them).
- A full run may abort on the [ticket 17](17-bench-lxml-thread-crash.md) crash. If so, run again.

**Left as is (observations):**

- urllib3's SOCKS `DependencyWarning` still prints on `bench run`, because `derived.py` imports trafilatura before `python_libs.py`'s suppression block.
- `derived.py` still catches `(ValueError, TypeError)` around trafilatura's and htmldate's metadata calls; `TypeError` can hide a bench bug, as in finding 7.
- `_encoding` maps labels with Python's codec names, not the WHATWG label table: `iso-8859-1` decodes as Latin-1, not as windows-1252 as browsers do. No corpus page is affected.
