# Design the package seams

Type: grilling
Status: open
Blocked by: 04, 06
Label: wayfinder:grilling

## Question

With the output contract ([Output contract](04-output-contract.md)) and the extraction strategy ([Choose the extraction strategy](06-extraction-strategy.md)) decided, where do `webharvest`'s module boundaries and Protocol seams go? Use `/codebase-design`. Revisit the provisional flat module list from [Package scaffolding decisions](08-scaffolding-decisions.md) #2 (`fetch`, `discover`, `prepass`, `extract`, `diagnostics`, `render`, `harvest`) with authority to change it. Questions to settle include: are boundary detection and HTML→Markdown conversion separate swappable stages with their own Protocols; is headless rendering a `Fetcher` (returns a DOM) or an `Extractor`, and where does escalation live; what the deep `Harvest` module takes and returns (the CLI's single seam); where the extraction-loss detector sits (raw HTML vs. Markdown); how non-Python extractors are wrapped (subprocess adapters); what the fakes in `tests/fakes.py` look like. Output: a module/Protocol map that the implementation slices follow, recorded as an ADR in `docs/adr/`. Must be resolved before any implementation slice beyond [Scaffold the package](11-scaffold-package.md).
