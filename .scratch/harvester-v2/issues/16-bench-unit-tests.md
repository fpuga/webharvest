# Should `bench/` have unit tests?

Type: grilling
Status: resolved
Blocked by: 05
Label: wayfinder:grilling

## Question

`bench/` is a dev tool outside the wheel ([Run the extractor benchmark](05-run-benchmark.md)). Which parts of it, if any, deserve unit tests in `tests/`, and who owns that rule? Use `/grilling`. Settle this before [Fix the bench scorer](13-fix-bench-scorer.md) and [Harden the bench pre-pass and runner](14-harden-bench-prepass-runner.md) write their tests.

### Current state (2026-12-11, commit `d055a78`)

- `tests/test_bench_scoring.py` (scorer) and `tests/test_bench_prepass.py` (pre-pass prototype) exist, both tier `unit`; 70 tests, passing.
- `docs/contributors/testing.md`, section "The benchmark is not tests", says: "Only its scorer, which will also score `webharvest`, has unit tests." `bench/README.md` line 5 says the same, while its "How it works" section cites `tests/test_bench_prepass.py`. The docs contradict the code and the rule lives in two files (AGENTS.md "One topic, one owner").
- `bench verify` re-runs every offline config and diffs `results.json` byte for byte: an end-to-end check of runner, adapters, pre-pass and scorer together, but only against today's snapshots.
- Coverage is measured on `src/webharvest` only; `bench/` does not count.

### Evidence from the 2026-12-11 code review

The review of commits `6d1d13e..d055a78` found scorer bugs the existing scorer tests did not catch (markers on the label's line never split, `unchecked.svg` read as yes, link emphasis), pre-pass bugs the pre-pass tests did not catch (`no-print` spans marked ✗, `role=img` figures losing their `<img>`), and runner robustness gaps no test covers (empty HTML, adapter errors escaping `run_one`). Details are in tickets 13 and 14.

### Starting position proposed by the agent (to challenge, not to adopt)

- **Scorer: yes.** It is the measuring instrument, and it will score `webharvest` itself (diagnostics, discovery). A wrong scorer silently changes the strategy decision ([Choose the extraction strategy](06-extraction-strategy.md)).
- **Pre-pass: provisional.** It is a prototype that v2 will own in `src/webharvest/`. Options: keep its tests and move them with the code when ported; drop them now and port the idea test-first later; or keep them only for the cases that move numbers.
- **Runner, adapters, report: no.** `bench verify` is their test; mocking subprocesses adds little.

### Questions to settle

1. Which `bench/` modules get unit tests, and with what bar (every rule in `corpus/README.md` has a test? only regressions?).
2. Do the pre-pass tests survive until the port, and does the port reuse them as its starting suite?
3. Are adapter error paths (bad JSON, missing tool, empty HTML) worth a test, or is a robust `run_one` enough?
4. Should `bench/` have its own tier or marker, or stay in `unit`? Should its tests count anywhere in coverage?
5. Who owns the rule: `docs/contributors/testing.md` only, with `bench/README.md` linking to it?

## Done when

The decision is recorded under `## Answer`, `docs/contributors/testing.md` states the rule (one owner), `bench/README.md` links to it instead of restating it, and tickets 13 and 14 know how to test their fixes.

## Answer

Decided with the human on 2026-12-11. The rule lives only in [`docs/contributors/testing.md`, "Tests for `bench/`"](../../../docs/contributors/testing.md#tests-for-bench); `bench/README.md` links to it, and `AGENTS.md`'s testing guardrail points to it for `bench/`.

Facts checked first: the 70 bench tests run in 0.05 s; with only them, line coverage of `bench/` was `scoring.py` 99 %, `prepass.py` 95 %, `model.py` 100 %, and 0 % for runner, report, corpus, configs and `__main__`. So the review's scorer bugs slipped past 99 % line coverage, and `bench verify` cannot see any of ticket 14's latent paths (no snapshot is empty, non-UTF-8 or yields bad JSON).

1. **Which modules, what bar.** Tests for what is a measurement or a rule v2 inherits: the scorer and the pre-pass. Scorer bar: every `expect` key and matching rule in `corpus/README.md` has a passing and a failing test, rule and tests change in the same commit, and every fixed bug gets a regression test. No line-coverage target for `bench/`. Rejected: "regressions only" (today's state, which let rules slip) and a coverage % (it pushes towards plumbing tests `verify` already covers).
2. **Pre-pass.** Same bar: a positive and a negative test per transformation (both review bugs were false positives). The tests survive until the port, move with the code as its first suite (`tests/test_bench_prepass.py` → `tests/test_prepass.py`, only the `body()`/`text()` helpers should change), and `bench/prepass.py` is then deleted so the benchmark calls `webharvest`'s pre-pass. Rejected: dropping them now (loses real-page cases and negatives) and keeping only number-moving ones (leaves false positives unprotected).
3. **Plumbing error paths.** A fixed bug gets a regression test when `bench verify` cannot catch it and the test needs no `subprocess` mock; otherwise a probe (command and result) in the ticket's Answer. Refactors are checked by `verify`. Rejected: "a robust `run_one` is enough" (an unverified claim) and subprocess-mocked adapter tests (they test the mock).
4. **Tier and coverage.** No `bench` tier or marker: tests take the tier of their I/O, live in `tests/test_bench_<module>.py`, run in the default suite and are selected by file name. `bench/` stays outside coverage; the gate measures `src/webharvest` only. Ported pre-pass tests start counting because they then test `src/webharvest/`.
5. **Owner.** `docs/contributors/testing.md` only. `bench/README.md` line 5 links to it and its pre-pass bullet drops "unit-tested in …"; `corpus/README.md` is unchanged.

**For [Fix the bench scorer](13-fix-bench-scorer.md):** every finding 1–8 starts as a failing test in `tests/test_bench_scoring.py` (or the test file of the module split off in finding 10). Each rule decision taken there (marker sets, `images` "in place", code-block language) changes `corpus/README.md` and its passing/failing tests together. Finding 10's split is checked by the existing tests plus targeted runs.

**For [Harden the bench pre-pass and runner](14-harden-bench-prepass-runner.md)** (a first reading; the ticket can refine it):

| Finding                                                                                 | Check                                                                                                                                     |
| --------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| 1–4 pre-pass                                                                            | tests in `tests/test_bench_prepass.py`, with negatives                                                                                    |
| 5 empty HTML                                                                            | tests: pre-pass and `scope()` on `""` (`unit`); `run_one` with a fake extractor on an empty snapshot under `tmp_path` (`integration`)     |
| 6 bad JSON / missing key                                                                | test, once parsing is a pure `_parse(stdout)` as in `remote.py`                                                                           |
| 8 charset                                                                               | test (pure)                                                                                                                               |
| 12 p90                                                                                  | test (pure)                                                                                                                               |
| 7 `except Exception`, 9 timeout, 10 offline, 11 missing tool, 13 `--live` with filters | probe recorded in the Answer                                                                                                              |
| smells                                                                                  | `bench verify` against the committed results (or, while ticket 15 is pending, targeted runs before and after)                             |
