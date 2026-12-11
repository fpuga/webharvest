# Should `bench/` have unit tests?

Type: grilling
Status: open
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
