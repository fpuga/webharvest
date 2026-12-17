# Loss detector, calibrated

Type: task (AFK)
Status: open
Blocked by: 25
Label: wayfinder:task

## Question

Add `LossDetector` and calibrate it with the bench.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Choose the extraction strategy](06-extraction-strategy.md) §8 and its 2026-12-16 comment (the detector reads the final Markdown).

Scope:

- `loss.py`: `LossDetector` (thresholds as fields, constants in `DEFAULT_EXTRACTOR`), `check(html, markdown) -> tuple[Diagnostic, ...]` emitting `no_content` or `suspected_loss` (`detail`: the signals and their values, e.g. `text coverage 0.52; li 123→22`).
- Two signals: text coverage and structural counts, as 06 §8 defines them.
- Calibration with `dataclasses.replace(DEFAULT_EXTRACTOR, loss=…)` variants in the bench; expose the measurement separately if the calibration needs the values below threshold.
- Acceptance criterion (06 §8): no `suspected_loss` on corpus pages without real loss, and a hit on a reduced fixture of each loss seen (xberg `<form>`, trailing section, dropped lists). Resolve or drop the counts behind the two C26 false positives (pgCompare pricing headings, ApexSQL KB images).

## Comments

**2026-12-16, from [ticket 25](25-port-prepass.md).** `DEFAULT_EXTRACTOR` now has `PREPASS_STEPS`. In the bench, a config's subject is built **without** the pre-pass, and `Config(…, prepass=True)` adds it (`with_prepass`). Build the calibration variants from `EXTRACTOR_WITHOUT_PREPASS` in `bench/configs.py` (`replace(EXTRACTOR_WITHOUT_PREPASS, loss=…)`), as the `scope-*` ones are. A variant of `DEFAULT_EXTRACTOR` run with `prepass=False` would still run the pre-pass under an id without `+pp`. 06 §8's coverage probes ran on the prototype's text round-trip. The in-DOM pipeline differs from it in URLs only, except Altova's footer, which has one extra empty list bullet (ticket 25's Answer), so re-measure rather than reuse those numbers.
