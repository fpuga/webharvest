# Harden the bench pre-pass and runner

Type: task (AFK after the decisions below)
Status: open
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
