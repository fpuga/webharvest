# Make the code, the contributor docs, the glossary and ADR 0001 agree

Type: grilling
Status: open
Blocked by: 24
Label: wayfinder:grilling

## Question

> Opened on 2026-12-16 by the human, from the second `/code-review` of ticket 24's commits (from `73201a5`, standards axis). It blocks [Pre-pass and absolute URLs](25-port-prepass.md) because 25 adds the next modules, and they should follow rules that agree with each other.

Use `/domain-modeling` and `/codebase-design`. The review found the places below where the code, `docs/contributors/python-code-guidelines.md`, `docs/contributors/testing.md`, `CONTEXT.md` and [ADR 0001](../../../docs/adr/0001-package-seams.md) contradict each other. For each one, decide which rule is right, then change the losing document, the code, or both. A change to ADR 0001 is a new ADR or a dated amendment, not a silent edit.

Read first: `.scratch/harvester-v2/map.md`; ADR 0001; the Answer of [`webharvest page` end to end](24-page-end-to-end.md) (choices 1, 3, 8 and 18); `CONTEXT.md`; the two contributor guides.

1. **Filesystem port and composition roots.**
   - `python-code-guidelines.md` says: "Abstract external I/O (HTTP, subprocess extractors, the headless browser, the filesystem) behind `typing.Protocol` ports" and "Instantiate concrete adapters exclusively at composition roots (`cli.py`, the benchmark, tests)".
   - ADR 0001 says the opposite: "The filesystem and the clock have no Protocol", and "`harvest` writes the output directory itself, through `OutputDir`".
   - So `harvest.py` builds `OutputDir`, a concrete filesystem adapter. That is right by the ADR and wrong by the guideline. `DirectoryImageSink` (slice 27) will meet the same question.
2. **Tiers per file.**
   - `testing.md` says: "Prefer one tier per file: when a module's tests need two tiers, the slower ones go in their own file".
   - `tests/test_output.py` is all `integration`, but its `TestSlug` is pure.
   - `tests/test_harvest.py` is all `integration`, but its `TestRequest` (request validation) is pure.
   - Decide whether these pure tests move to `unit` files, or whether the rule should say when a few pure tests may stay in a slower file.
3. **"Report" in the glossary.**
   - `CONTEXT.md` lists "report" under the Manifest's _Avoid_.
   - ADR 0001 names the seam's result `HarvestReport`, and its docstring calls it "The manifest's content".
   - Decide whether `HarvestReport` is the manifest under another name (then rename it), or a different concept (then name it in `CONTEXT.md`, and narrow the _Avoid_).
4. **ADR 0001's module map** does not list `decode.py`. Ticket 24 added it (choice 1) as a stage shared by `harvest` and the bench, and ticket 35 will extend it. Also check the rest of the map against `src/webharvest/` as it stands.

Out of scope, unless the human adds it: the summary's collapsing rule narrows ticket 04 (24's choice 13).

Done when every point has a decision recorded in the Answer, the documents and the code agree, `./scripts/lint.sh --all` and `./scripts/test.sh` pass, and `bench verify` passes if any code moved.
