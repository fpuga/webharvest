# Design the package seams

Type: grilling
Status: open
Blocked by: 04, 06
Label: wayfinder:grilling

## Question

With the output contract ([Output contract](04-output-contract.md)) and the extraction strategy ([Choose the extraction strategy](06-extraction-strategy.md)) decided, where do `webharvest`'s module boundaries and Protocol seams go? Use `/codebase-design`. Revisit the provisional flat module list from [Package scaffolding decisions](08-scaffolding-decisions.md) #2 (`fetch`, `discover`, `prepass`, `extract`, `diagnostics`, `render`, `harvest`) with authority to change it. Questions to settle include: are boundary detection and HTML→Markdown conversion separate swappable stages with their own Protocols; is headless rendering a `Fetcher` (returns a DOM) or an `Extractor`, and where does escalation live; what the deep `Harvest` module takes and returns (the CLI's single seam); where the extraction-loss detector sits (raw HTML vs. Markdown); how non-Python extractors are wrapped (subprocess adapters); what the fakes in `tests/fakes.py` look like. Output: a module/Protocol map that the implementation slices follow, recorded as an ADR in `docs/adr/`. Must be resolved before any implementation slice beyond [Scaffold the package](11-scaffold-package.md).

## Comments

**2026-12-13, inputs from [Choose the extraction strategy](06-extraction-strategy.md).** The stages and their order are decided there (§3); where their seams go is this ticket's.

- **Stages, in order:** status/challenge gate → escalation check on the static DOM (render replaces the DOM) → pre-pass (whole page) → main content (`CONTEXT.md`) → body images on the main-content DOM (`data:` decoding, `--download-images`) → converter (markdownify) → Markdown post-processing. Metadata is read in parallel from the original DOM, before the pre-pass. The loss detector compares the converter's input DOM with its Markdown.
- **Markdown post-processing slot:** empty in v2, but the human asked for an ordered slot so a later Markdown → Markdown transformation moves no seam.
- **One converter**, no cascade or arbitration; boundary detection (main content) and conversion stay separate stages.
- **Requirement:** the bench imports webharvest's stages (pre-pass, main content and its threshold, converter and its options, metadata reader) instead of copying them, so re-measuring with new library versions or pages is `bench run`, and webharvest itself becomes a bench subject. Stage configuration must be explicit enough for the bench to build it.
- **Threads:** the main-content stage, the metadata reader and the pre-pass all parse with lxml; see the map's note on per-thread dictionaries (ticket 17).
