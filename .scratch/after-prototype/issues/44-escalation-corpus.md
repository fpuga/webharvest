# Escalation cases in the corpus

Type: task (AFK)
Status: open
Blocked by: —
Label: wayfinder:task

> Moved on 2026-12-21 from [harvester-v2](../../harvester-v2/map.md) to [after-prototype](../map.md), by the human's split of that map. It keeps its number; links to other tickets point to harvester-v2 unless they moved too. Its blockers there (33) are resolved.

> Opened on 2026-12-20 from [Render and escalation](../../harvester-v2/issues/29-render-escalation.md), at the human's request. The corpus has six HAR cases, of which two are JavaScript-rendered (pgCompare pricing, Devart ordering), and nothing measures the decision to render: 29's probes of the escalation signals were one-off scripts. Signal 1 had to be narrowed after the fact (Postgres.ai's reading-progress bar), which a scored negative case would have caught.

## Question

Add cases that exercise the render, so that the bench scores the escalation decision (rendered or not), the rendered content and the wait condition through `WebharvestSubject`.

Read first: `.scratch/harvester-v2/map.md`; the Answer and Comments of [29](../../harvester-v2/issues/29-render-escalation.md) and [ADR 0002](../../../docs/adr/0002-headless-runtime.md); [06](../../harvester-v2/issues/06-extraction-strategy.md) §7 and its comments (signal 1 narrowed on 2026-12-20); [33](../../harvester-v2/issues/33-webharvest-bench-subject.md); `corpus/README.md`; `bench/README.md`.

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
- Added on 2026-12-21 by the human, from 33's code review: a `diagnostics: [suspected_loss]` case, a captured page on which markdownify loses content, scored through `WebharvestSubject` (33's Question asked for it; no corpus page triggers the loss detector, 28's Comment).

## Comments

**2026-12-21, from [webharvest as a bench subject](../../harvester-v2/issues/33-webharvest-bench-subject.md).** What `WebharvestSubject` (C33 `webharvest@replay`, `bench/extractors/harvest.py`) offers this ticket:

- It runs `harvest()` with `--render auto`: the escalation signals run on the static snapshot, and a render is served by `SnapshotRenderer` from `rendered.html` and the `har` block of `meta.json` (`final_url`, `status`, `wait_condition`). So a `har: true` case scores the decision and the rendered content together, through the gate. Today only pgCompare pricing renders (signal 1: `loading indicator <span role="status" aria-busy="true"> and 3 more; waited for networkidle`); Devart ordering does not, an accepted miss.
- A page whose signals fire without a `rendered.html` keeps its static content with a bench-only `render_error` (`no rendered.html captured for …`): Devart docs and xSQL's frame page and navigation frame. Recording them with `--har` turns those into real renders. Expect the Devart docs boilerplate this ticket wants to measure.
- Its `diagnostics` are the requested record's codes, so the existing keys can score the decision without a new scorer: `diagnostics: [rendered]` for a positive case. A negative case ("not rendered") has no key yet: a `not_diagnostics: [code]` key, or the `rendered: true|false` key the Question proposes, is this ticket's to decide, with its scorer tests.
- C33 records no `pipeline_diagnostics`. To read the signals' evidence or `waited_for` in `results.json`, record the requested record's diagnostics as `code: detail` there, as `ExtractorSubject` does for the loss detector, and widen `RESULTS.md`'s "Loss detector" section, or give it a section of its own.
- `--render always` per case (Redgate's tree, Devart ordering) would need a case key, as `max_pages` became one in 33; `WebharvestSubject` takes the mode in one place (`harvest()`).
- The 10 s settling limit cannot be measured offline: `SnapshotRenderer` returns the captured DOM instantly. Only `waited_for` is replayed.
