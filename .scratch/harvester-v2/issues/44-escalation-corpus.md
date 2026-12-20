# Escalation cases in the corpus

Type: task (AFK)
Status: open
Blocked by: 33
Label: wayfinder:task

> Opened on 2026-12-20 from [Render and escalation](29-render-escalation.md), at the human's request. The corpus has six HAR cases, of which two are JavaScript-rendered (pgCompare pricing, Devart ordering), and nothing measures the decision to render: 29's probes of the escalation signals were one-off scripts. Signal 1 had to be narrowed after the fact (Postgres.ai's reading-progress bar), which a scored negative case would have caught.

## Question

Add cases that exercise the render, so that the bench scores the escalation decision (rendered or not), the rendered content and the wait condition through `WebharvestSubject`.

Read first: `.scratch/harvester-v2/map.md`; the Answer and Comments of [29](29-render-escalation.md) and [ADR 0002](../../../docs/adr/0002-headless-runtime.md); [06](06-extraction-strategy.md) §7 and its comments (signal 1 narrowed on 2026-12-20); [33](33-webharvest-bench-subject.md); `corpus/README.md`; `bench/README.md`.

Why it waits for 33: only `WebharvestSubject` runs `harvest`, the one place where signals, the render and the `rendered`/`render_error` diagnostics happen; `ExtractorSubject` scores a given HTML input.

What is missing (candidates to find and check at capture; none chosen yet):

| Gap | Cases wanted |
| --- | --- |
| No real single-page application: signal 3 fires only on challenges and a frameset, signal 2 only on Devart docs pages that pass statically | 2–3 client-side rendered pages: a React or Vite shell, a Vue or Nuxt SPA, a docs portal that mounts everything in `#root` |
| Signal 1 has one positive (pgCompare) and one negative (postgresai-lock-timeout) | pages with a real spinner (`aria-busy`, an indeterminate `role=progressbar`), and negatives with live regions or progress bars with a value |
| Misses like Devart ordering (empty containers, no generic mark) | more pricing, ordering or configurator pages, to see whether a generic signal exists or `--render always` stays the answer |
| The wait condition | a page that never goes quiet (chat widget, polling), to check the 10 s settling limit with real content |
| Boilerplate a render adds on a page with no marked main region | Devart docs (in the corpus) and one or two more, to measure the noise |

Scope:

- Corpus format: a key for the escalation decision (for example `rendered: true|false`, or `diagnostic: rendered` with the existing `diagnostic*` keys), decided here and documented in `corpus/README.md`'s table, with a passing and a failing scorer test (`docs/contributors/testing.md`).
- Capture: the new cases with `har: true`; align `corpus/capture.py`'s wait with `ChromeRenderer`'s (network idle or 10 s after `load`, ADR 0002) before recapturing, as the map's fog says.
- Every expected string copied from the captured snapshot, as the manifest's header requires.
- Regenerate `bench/RESULTS.md`; `bench verify`; report the signals' precision and recall over the corpus.
