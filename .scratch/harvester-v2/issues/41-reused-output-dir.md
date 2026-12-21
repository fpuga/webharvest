# A reused output directory: stale images and cleaning `DIR`

Type: task (HITL decision first, then AFK)
Status: resolved
Blocked by:
Label: wayfinder:task

> Opened on 2026-12-18 by the human, from the code review of [Skill for `webharvest page`](38-skill-for-page.md). That review found that `--help`'s new sentence about a reused `DIR` is literally true but leaves out a case: a page harvested again keeps the previous run's images inside its own `<slug>.images/` folder.

## Question

What should `page` do when `--out-dir` already holds files? Is a cleaning command or flag needed?

Read first: `.scratch/harvester-v2/map.md`; the Answer of [Output contract](04-output-contract.md) (files, manifest, exit codes); the Answer of [Body images](27-body-images.md) (`<slug>.images/`, `DirectoryImageSink`); the Answer and the last Comment of [38](38-skill-for-page.md) (the reused-`DIR` sentence of `--help`, approved by the human); [Crawl scope](19-crawl-scope.md) and [Crawl and discovery](31-crawl-discovery.md), because a crawl writes many pages into one `DIR`; `docs/contributors/cli.md`; `CONTEXT.md`.

What `page` does today (`webharvest` 0.1.0 at `f56d81c`). `--help` says: "DIR may already hold files: manifest.json lists only this run's pages, a page's files replace those of the same name, and other files are kept." I reproduced the behaviour on 2026-12-18 with a local page served on `127.0.0.1`, harvested three times into the same `DIR`:

| Run | Page | `<slug>.images/` afterwards | Links in `<slug>.md` |
| --- | --- | --- | --- |
| 1, `--download-images` | two images | `01-a.png`, `02-b.png` | both local |
| 2, `--download-images` | one image | `01-a.png`, **`02-b.png`** | `01-a.png` only |
| 3, without the flag | one image | `01-a.png`, **`02-b.png`** | the web URL |

`DirectoryImageSink._save` (`src/webharvest/output.py`) creates the folder with `mkdir(exist_ok=True)` and never empties it. A page whose folder holds images that no link points to looks complete when it is copied with its folder, as the skill's step 5 says to do. Nothing in `manifest.json` lists the folder's files, so an agent cannot tell the stale ones apart. `test_harvest.py::TestOutputDirectory::test_a_second_run_replaces_its_own_files_and_keeps_the_others` checks only the `.md` files.

The `.md` files from an earlier run that the new manifest does not list also stay (38's live runs). The skill tells agents to use a new, empty `DIR`, but nothing enforces it.

Options to put to the human (not decided):

1. **Replace a page's whole `<slug>.images/` folder** when the page is written again, with or without `--download-images`. Only that page's own files change, which keeps `--help`'s sentence true at the folder level. This is a behaviour change, so `--help` must say it.
2. **Refuse a non-empty `DIR`** unless a flag allows it (`--force`, `--overwrite`): the CLI enforces what the skill only recommends. This is a contract change: a new flag and a new exit 2 case.
3. **A flag that empties `DIR` first** (`--clean`), or a subcommand that removes what a manifest lists. It deletes files, so it needs a guard: only files that a webharvest manifest lists, never unknown files.
4. **Document only**: say in `--help` that a page's images folder can keep images from earlier runs. No code changes.

These options can be combined (1 with 2 or 3). Things to weigh: how `crawl` (31) will resume or update an earlier harvest; whether a consumer (`database-diff-tools`, `deep-research`) reuses a `DIR` on purpose; and that webharvest deletes nothing today.

Scope after the decision: the code, a test for every documented case (the images folder included), `--help`, and the skill's step 2 and step 5 in the same commit; a `BREAKING CHANGE:` footer if the contract changes.

## Comments

**2026-12-20, from [Crawl and discovery](31-crawl-discovery.md).** `crawl` writes into `DIR` exactly as `page` does (same `OutputDir`), so a crawl repeated into the same `DIR` has the same stale-images case, multiplied by its pages. The skill tells agents to rerun a crawl with a larger `--max-pages` into a new `DIR` (19, decision 6). Crawl resumption stays in the map's fog and leans on what this ticket decides: reading an earlier `manifest.json` needs its `DIR` to be trustworthy.

## Answer

**2026-12-21, decided by the human.** `page` and `crawl` refuse an `--out-dir` that exists and holds any entry (hidden files included): exit 2, before any fetch, with a message on stderr. No flag allows it. A missing or empty `DIR` is used as today. Option 1 (replacing a page's `<slug>.images/`) is **not** implemented; options 3 (`--clean`) and 4 (document only) are rejected.

Why, weighed against a future idempotent crawl (the human asked for this before deciding):

- Resuming a crawl needs a `DIR` it can trust: a manifest that describes every file in it, each page's `.md` and images from the same run, slugs stable across runs, and the crawl's state. The manifest already holds that state: harvested pages plus the unfetched queue as `skipped` with `max_pages_reached` (`crawl.py`, checked 2026-12-21).
- Two models remain open for resumption: **A**, one `DIR` per run with an explicit opt-in (`--resume`) that reads the earlier manifest, keeps its pages and slugs, and fetches the rest; **B**, `DIR` as a cumulative store whose manifest merges entries by URL across runs. Refusing now fits both: A's opt-in, or B's merge, loosens the refusal, which breaks no consumer; adding a refusal later would be a breaking change. A flag now (`--overwrite`) would be one more to keep beside `--resume`.
- `--clean` deletes what a resume would reuse. Documenting only leaves `DIR` untrustworthy for both models.
- With the refusal, a page's images folder cannot hold another run's images: slugs are unique within a run, and `PageFiles.discard` removes a failed page's images and empty folder before its slug is freed. Option 1 would be code no CLI path reaches; it belongs to the resumption design (a resume that harvests a page again must replace its folder and reuse the earlier manifest's slugs).

Cost: `wiki-ingest` today writes several calls into one `/tmp/wiki-research-<slug>/web` (`database-diff-tools/.agents/skills/wiki-ingest/references/tool.md:24-25`, read 2026-12-21); at the consumer migration it needs one call per task or one `DIR` per call, as the skill already advises. `deep-research` uses one `DIR` per topic.

Scope: `OutputDir` refuses a non-empty `DIR`; `--out-dir`'s help, the exit-code 2 line and `webharvest help output` say so (the reused-`DIR` sentence of 38 is replaced); the skill's step 2; tests at each level; a `BREAKING CHANGE:` footer.

## Comments

**2026-12-21, after the resolution.** At the human's request, the refusal was committed as `feat(output): refuse an --out-dir that is not empty`, with no `!` and no `BREAKING CHANGE:` footer, although the scope above and `AGENTS.md` ask for one on a contract change: the human does not want to mark a breaking change yet. The map's decision line says so.

**2026-12-21, code review of the two commits.** Two axes (standards, spec). Fixed and folded into the original commits: `OutputDir` refuses a non-empty `DIR` through a helper, `_refuse_unless_empty`; a `--out-dir` that is a file or a broken symlink now fails with "is not a directory" instead of "cannot create …: File exists" (the human's decision, a message that predates this ticket; exit 2 unchanged); `crawl` is tested against a non-empty `DIR` at the run and CLI levels, with a hidden file; the test cases and names are clearer, and so is `harvest`'s docstring. Map: the decision line says the commit has no `BREAKING CHANGE:` footer, and re-queuing `max_pages_reached` in crawl resumption is now a candidate, not taken from the Answer (the human). Left as is: the skill's "a new `DIR`" is kept, being stricter than the contract's "missing or empty" (the human); an empty `DIR` that already exists is already tested (most tests harvest into `tmp_path`); `pyproject.toml` stays at 0.1.0, because nothing has been released.
