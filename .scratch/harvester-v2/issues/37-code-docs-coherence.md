# Make the code, the contributor docs, the glossary and ADR 0001 agree

Type: grilling
Status: resolved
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

## Answer

Resolved on 2026-12-16 in a grilling session with the human (`/grilling`, `/domain-modeling`, `/codebase-design`), then implemented. Each point names the side that won and what changed.

### 1. Filesystem port and composition roots: the guideline loses, ADR 0001 stays

- **Rule:** network and process I/O enters through a port whose adapter a composition root builds (`cli.py`, the bench, the tests). Outside them, a module builds only objects over the filesystem, or objects composed of ports it was given. So `harvest` builds `OutputDir` from `request.out_dir`, and `OutputDir` will build each page's `DirectoryImageSink` from the slug and the `Fetcher` it received (decision 11 of [ticket 12](12-package-seams.md)). No module builds an adapter over a third-party client.
- **Why:** the human asked whether strict layering pays off in the medium term. It does where the I/O is slow, flaky or third-party, because a module that builds its own HTTP client or browser can no longer be faked or replayed by the bench. It doesn't for the filesystem and the clock, which have local stand-ins (`tmp_path`, injected functions). An injected `OutputDir` factory would be a seam with only one adapter.
- **Enforced, not only written:** ruff `TID251` now bans `webharvest.fetch.HttpxFetcher` in `src/`. `cli.py` imports it with a `noqa` on that one line, not a per-file ignore. Ruff's per-file ignores turn off the whole rule, which would also lift the `httpx` and lxml bans in `cli.py`.
  - Probed with ruff 0.17.6: the ban catches `from webharvest.fetch import HttpxFetcher`, `webharvest.fetch.HttpxFetcher` and `fetch.HttpxFetcher` (3/3). Removing the `noqa` makes `cli.py` fail.
- **Trigger to revisit:** when a second kind of output appears (stdout, an archive, an in-memory directory for the bench), `OutputDir` becomes a port that `cli.py` builds. This is written in `docs/contributors/architecture.md`.
- **Changed:**
  - `python-code-guidelines.md`: the ports, "no port for the filesystem and the clock", "build what varies at a composition root / a module may build what it alone determines", and the `cli.py` bullet.
  - `ruff.toml`, `cli.py`.
  - `AGENTS.md`'s description of `cli.py`.
  - The guideline's "an `extractors/` package first" contradicted the ADR's `webharvest/extract/`. It now links to the ADR.

### 2. Tiers per file: the rule changes, and the pure tests move

- **Rule** (`testing.md`):
  - Every file has one tier. There are no mixed files: the human ruled them out.
  - Tests are grouped by the module they test and, within it, by topic. When a module needs two tiers, its tests are split by topic, whichever tier is larger.
  - The file is named after its topic, never its tier (`test_dom_threads.py`, `test_output_slug.py`). Only the marker sets the tier.
  - `tests/` mirrors `src/webharvest/`: flat now, and a folder per subpackage later (`tests/extract/…`). There are no folders per tier, which would duplicate the tree once subpackages exist.
- **Why:** the old rule ("the slower ones go in their own file") named files by tier in practice. It also didn't cover the case where most of a module's tests are the slow ones.
- **Moved:**
  - `TestSlug` → `tests/test_output_slug.py` (`unit`).
  - `TestRequest`'s two validation tests → `tests/test_harvest_request.py` (`unit`, `TestValidation`, with no `tmp_path`: validation never touches the directory). The directory tests stay in `tests/test_harvest.py` as `TestOutputDirectory`.
  - `uv run pytest -m unit` now selects these 20 tests.
- **(unverified)** With `tests/__init__.py`, two files of the same name in different `tests/` folders need their own `__init__.py`, or a suitable pytest `importmode`. To check when the first subpackage moves.
- **A design hint, not a rule:** a module whose tests span two tiers often holds pure logic that could live apart from its I/O. In `output.py` that is `slug` and the frontmatter's YAML. Splitting them today would create a shallow one-function module, so they stay. See the comment in [Body images](27-body-images.md).

### 3. "Report" in the glossary: `HarvestReport` was the manifest, renamed

- `HarvestReport(records, run, manifest_path)` held exactly what `manifest.json` holds, plus its path. That is not a separate concept. `CONTEXT.md` is unchanged ("report" stays under the Manifest's _Avoid_).
- **Code:**
  - `manifest.Manifest(records, run)`, without a path: the content doesn't know where it is stored.
  - `harvest(...) -> Manifest`, rebuilt after each page.
  - `manifest_json(manifest)` and `OutputDir.write_manifest(manifest)`.
  - `summary(manifest, manifest_path)`. The CLI passes `manifest_path(request.out_dir)`, which it already computed for the interruption message.
- `docs/contributors/cli.md` is updated. ADR 0001's body keeps `HarvestReport` as the design of its date (see 4).

### 4. ADR 0001's module map: no amendments; a living architecture document

- Compared with `src/webharvest/` on 2026-12-16:
  - The only existing module missing from the map is `decode.py`.
  - The modules listed but not yet built (`robots`, `wayback`, `render`, `escalation`, `prepass`, `images`, `metadata`, `loss`, `discover`) are the target design, with their tickets. So are the missing interface parts (`Extractor.loss`, `extract(dom, *, images)`, `Renderer | None`, the request's fields).
  - Out of date in the ADR: `decode.py`; the media-type branch of [ticket 34](34-plain-text-markdown.md) decision 9; the TID251 attribute check, still marked unverified but verified in [ticket 22](22-pipeline-core.md); and `-> Manifest`.
- **Decision:** the human rejected appending amendments to ADRs, because they make the record harder to read for humans and LLMs, and the history is in git. Instead:
  - **`docs/contributors/architecture.md`** (new) owns the package as it is: the seam, the per-page flow, the extraction pipeline, the ports table (only existing ports and adapters), the trigger from point 1, and the module map. Each change that alters them updates it in the same commit.
  - **ADR 0001:** only its Status line changed. It now says its module map, flow and signatures are the design as of 2026-12-16, and links to `architecture.md`.
  - **`docs/adr/README.md`:** a record is dated, and once accepted only its Status changes. Details that move with the code belong to `architecture.md`. A change to a record's _decision_ is a new record that supersedes it. There are no appended amendments.
  - **`./scripts/lint.sh`** always compares the module map with `src/webharvest/*.py`. Probed: deleting the `decode.py` row and adding `src/webharvest/zz_probe.py` printed `only in src: decode.py` and `only in src: zz_probe.py`, and lint failed. Restored after the probe.
  - **`AGENTS.md`:** `architecture.md` is in the owners list, with when to read it.
- **Ticket 34 is not reopened:** its "ADR 0001 stays as dated" holds. `passthrough.py` and the media-type branch go into `architecture.md` when [Text pages](35-text-pages.md) implements them (comment there).

### Verification

- `./scripts/lint.sh --all`: clean.
- `./scripts/test.sh`: 427 passed, coverage of `src/webharvest` 100 % (690 statements).
- `uv run python -m bench verify`: "results.json is up to date".

### Changes the ticket did not ask for

- `python-code-guidelines.md`: the first subpackage now links to ADR 0001 instead of saying `extractors/`.
- The `HttpxFetcher` ban in `ruff.toml` and the `noqa` in `cli.py`.
- The module-map check in `scripts/lint.sh`, and its line in `--help`.
- `docs/contributors/architecture.md`, its entries in `AGENTS.md`, and the rule in `docs/adr/README.md`.
- `TestRequest`'s directory tests renamed `TestOutputDirectory`; `test_the_report_holds_the_manifests_records` became `test_returns_the_manifest_it_wrote`, which also checks the returned manifest against the file.
- Comments in tickets 27, 29 and 35 about what they inherit from this one.
