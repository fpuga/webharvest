# Image-borne evidence diagnostic

Type: task (AFK)
Status: open
Blocked by: —
Label: wayfinder:task

> Moved on 2026-12-21 from [harvester-v2](../../harvester-v2/map.md) to [after-prototype](../map.md), by the human's split of that map. It keeps its number; links to other tickets point to harvester-v2 unless they moved too. Its blockers there (27) are resolved.

> Opened on 2026-12-17 by the human's decision in [Body images](../../harvester-v2/issues/27-body-images.md): the output contract has `image_evidence` (04, "harvested"; the map's Notes: "flag likely image-borne evidence in diagnostics"), and `Code.IMAGE_EVIDENCE` exists in `diagnostics.py`, but no implementation slice owned it. The rule needs more than the corpus' single case to be told from a fit, so it is calibrated here, the way [ticket 28](../../harvester-v2/issues/28-loss-detector.md) calibrates the loss detector.

## Question

When does a harvested page get `image_evidence`, and with which `detail`, so that an agent knows the page holds facts only its images show and reads them (the agent is multimodal: no OCR in webharvest, map "Out of scope")?

Read first: `.scratch/harvester-v2/map.md`; [Output contract](../../harvester-v2/issues/04-output-contract.md) "Images" and its manifest example (`"detail": "3 images inside a table"`); the Answer of [Body images](../../harvester-v2/issues/27-body-images.md) (the stage that sees every `<img>` of the main content, `localise_images`); `corpus/README.md` (`diagnostics` key, `image-evidence` pattern); `CONTEXT.md` before naming the concept.

What [ticket 27](../../harvester-v2/issues/27-body-images.md) measured (2026-12-17, probe `img_rules.py` in that session's scratchpad: `DEFAULT_EXTRACTOR`'s pre-pass and main content on the 29 static snapshots with images):

- The corpus has **one** `image_evidence` case, `redgate-sdc-data-types-png`: a compatibility matrix shipped as a PNG, an `<img>` with no alt and `width="600"` inside a `<p><span>`, after the sentence "The table below shows which data types can be compared:". It is **not** inside a `<table>`.
- **Rule A, images inside a `<table>`** (04's example) fires on 4 pages, all of them tables whose cells are images: Altova editions (176) and what's new (424), ApexSQL KB (13), pgCompare pricing (3). It misses the SDC case.
- **Rule B, images with no alt, outside `a`/`nav`/`header`/`footer`/`noscript`, not declared under 100 px** fires on SDC and on 12 other pages: screenshots (SCO switches), header images (thebuild), logos, Percona's texture images. That is 13 of 29 pages for 1 real case.

Scope:

- Add corpus cases first: pages whose evidence is in images (a matrix as a PNG, a table of check-mark images, a screenshot of a configuration) and pages with only decorative images, each with `diagnostics: [image_evidence]` or a note that it must not fire. Minimal fixtures per pattern under `tests/fixtures/`.
- Measure candidate rules on them (A, B, combinations, the text around the image) and put the choice to the human before implementing it, with the numbers.
- Where the stage goes (in `localise_images`, or a stage of its own after it), and the `detail` (what an agent needs to find the images: how many, where).
- `--help` documents the code (the output contract's owner); `skills/webharvest/SKILL.md` says what the agent does with it if [ticket 38](../../harvester-v2/issues/38-skill-for-page.md) is done by then.

## Comments
