# Pre-pass and absolute URLs

Type: task (AFK)
Status: open
Blocked by: 22, 37
Label: wayfinder:task

## Question

Port the DOM pre-pass into `src/webharvest/prepass.py` as `DomStep`s, with its tests, and widen the link rewriting to absolute URLs.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Choose the extraction strategy](06-extraction-strategy.md) §4; [Harden the bench pre-pass and runner](14-harden-bench-prepass-runner.md) (agreed rules); [ticket 16](16-bench-unit-tests.md) (the prototypes' bar).

Scope:

- `PREPASS_STEPS`: the seven transformations of `bench/prepass.py`, each a `DomStep`, in order; `DEFAULT_EXTRACTOR` uses them.
- Every `href` and `src` resolved against `dom.base_url`.
- Bench: the text-to-text pre-pass for third-party subjects becomes `serialise` of `PREPASS_STEPS` applied to `parse(html, url)`; delete `bench/prepass.py`; its tests move to `tests/test_prepass.py`.

Done when `bench verify` passes or every moved row is explained in the Answer (expected: none, since the scorer already resolves URLs).
