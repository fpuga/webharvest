# Progressive disclosure for `--help`

Type: grilling
Status: resolved
Blocked by:
Label: wayfinder:grilling

> Opened on 2026-12-18 by the human, during [Access options](20-access-options.md): `--help` is growing too large, and values such as the timeouts only help when something has gone wrong, which is when a diagnostic's `detail` already carries them (20, decision 1).

## Question

How does webharvest's manual stay readable as it grows: what goes in `webharvest --help` and `webharvest page --help`, what moves to a deeper layer, and which layer?

Read first: `.scratch/harvester-v2/map.md`; `docs/contributors/cli.md` ("Help is the manual"); `AGENTS.md` ("One topic, one owner": `--help` owns flags, environment variables, exit codes and output format; the skill owns when and how agents use it); the Answer of [Output contract](04-output-contract.md) and of [Skill for `webharvest page`](38-skill-for-page.md) (`TestSkill`, the `--help` additions the human approved); the current `src/webharvest/cli.py` help constants and `skills/webharvest/SKILL.md`.

Size on 2026-12-18 (`webharvest` 0.1.0): `webharvest page --help` 115 lines / 832 words, `webharvest --help` 111 lines / 806 words, of which the diagnostics table about 31 lines. Still to come: `--render` (29), `crawl` and its options (19, 31), `--wayback` (32), new diagnostics (`rendered`, `render_unavailable`, `robots_disallowed`, `max_pages_reached`, `wayback`, `image_evidence`…).

Questions to settle:

1. **Layers.** A short `--help` (usage, options, exit codes, a pointer) plus a reference reached by `webharvest help <topic>` (`output`, `diagnostics`, `frontmatter`…), a `--help-<topic>` flag, a man-page-like `webharvest reference`, or content moved into the skill. What agents read first and what they reach only when a page went wrong.
2. **What stays at the top.** Which parts of today's text an agent needs before running (flags, precedence, exit codes, where the manifest is) and which only after (the frontmatter field list, the text-page rules, the slug rule, `<slug>.images/` naming, each diagnostic's meaning).
3. **Ownership.** Whether the deeper layer is still "`--help`" as owner of the output format (`AGENTS.md`), and whether the skill points to it instead of repeating it.
4. **Tests.** How the `cli` help test (precedence, every `ExitCode`) and `TestSkill` (the skill's one action per diagnostic code against `page --help`'s table) follow the content to its new place.
5. **When.** Ideally before [29](29-render-escalation.md), [31](31-crawl-discovery.md) and [32](32-wayback.md) add their text, though it blocks none of them.

Output: the layout, recorded in this ticket's Answer, and an implementation slice (or this ticket's own commits, if small) that moves the text, updates `docs/contributors/cli.md` and the skill in the same commit.

## Answer

Resolved on 2026-12-18 in a grilling session with the human, after a web search on CLI help for agents and progressive disclosure: [research note](../research/42-help-progressive-disclosure.md). Nothing was implemented: [Help topics and a short `--help`](43-help-topics.md) does it, before [Render and escalation](29-render-escalation.md), [Crawl and discovery](31-crawl-discovery.md) and [Wayback](32-wayback.md) add their text. No ADR: the layout is reversible text in `cli.py`.

### Facts checked (2026-12-18)

- **Size and duplication.** `webharvest --help` 120 lines / 904 words, `webharvest page --help` 124 lines / 930 words (`webharvest` 0.1.0 at `79c0df0`, `wc -lw`). Both print the whole manual; `diff` shows they differ only in the usage line, the positional arguments and the options block. `crawl` would add a third copy.
- **Width.** Nothing in `cli.py` or the tests fixes the help's width: argparse takes it from `COLUMNS` or the terminal (`shutil.get_terminal_size`, which falls back to 80 columns without a terminal), so an agent reading through a pipe gets 80 columns.
- **Precedents, run locally.** `gh help` lists help topics beside its commands (`environment`, `exit-codes`, `formatting`, `reference`); `git help <concept>` prints concept guides; `uv --help` is "the concise help" and `uv help <command>` the long one.
- **Sources** (research note): agent skills load one level eagerly and the rest on reference, with the cue saying when (Anthropic, Google skill-reach); the one controlled study found that one level of disclosure helps as material grows and a second routing level "never helps and sometimes breaks accuracy" (arXiv 2607.17598, abstract only; long books, not CLI manuals: the transfer is an inference); practitioner posts agree that agents start from `--help`, that each subcommand has its own, and on concrete examples (clig.dev, Enyioha, ACLI). No measurement of how agents use help topics was found.

### Decisions

1. **Two layers, as `gh` does.** Layer 1 is a short `--help` per command; layer 2 is `webharvest help <topic>`. No third level.
2. **What goes where.** Layer 1 holds what changes how webharvest is called or what to look at first (exit code → stdout → manifest); a topic holds what is needed to interpret one result.
   - `webharvest --help`: one-line description, the commands (`page`, `help`, later `crawl`), the topics each with *when* to read it, the exit codes (shared by every command), `--version`. No examples.
   - `webharvest page --help`: usage, options, the configuration table (flag > `WEBHARVEST_*` > default), what `DIR` holds in about three lines (`manifest.json` is the record, `<slug>.md`, `<slug>.images/`), stdout is a summary and stderr logs, the exit codes, a pointer to each topic with when to read it, and **two examples** (one URL; several URLs with `--download-images`). No `jq` query: what to do with the result is the skill's.
   - Topics:

     | Topic | Today's text that moves there | When to read it |
     | --- | --- | --- |
     | `output` | `manifest.json`'s schema and fields, the slug rule, the frontmatter fields, ✓/✗, `<slug>.images/` and its names, a reused `DIR`, the order of the stdout summary | to read the manifest or a `.md` |
     | `diagnostics` | the code table (code, outcome, meaning), the 429/503 retry, the `robots.txt` failures | when a page is not `harvested`, or has diagnostics |
     | `text-pages` | the `text/plain` / `text/markdown` rules (passthrough, own frontmatter, title, relative links, images) | when a page's `extractor` is `passthrough(…)` |

   - A command's own options stay in that command's `--help` (`crawl`'s scope options in `crawl --help`). What 29 and 32 add for reading a result (new diagnostics, `wayback_url` in the frontmatter) goes to `diagnostics` and `output`; a new topic only when the case asks for one.
3. **Ownership.** `--help` and `webharvest help <topic>` are one owner, the output contract's: a topic is generated by `cli.py`, ships with the installed version and changes only with the human's approval, as `--help` does today. `AGENTS.md`, `docs/contributors/cli.md` and the skill name both. The skill points to the topics instead of restating them, keeps its action per code, and adds the cue for layer 2: when a run was not clean, read `webharvest help diagnostics` before acting.
4. **The `help` subcommand.** `webharvest help` = `webharvest --help`; `webharvest help page` = `webharvest page --help`; `webharvest help <topic>` prints the topic as plain text to stdout, exit 0; an unknown name exits 2 with `unknown help topic '<name>'` and the list of commands and topics on stderr. Commands and topics share one namespace (no topic named like a command). `help` takes no option and does no I/O. No `--json` or `introspect` (ACLI's proposal): no real case asks for it, and the contract's JSON is the manifest.
5. **Tests.** Every `TestHelp` assertion follows its text to its layer (the configuration in `page --help`; the exit codes in both layer-1 helps; manifest, frontmatter, slug, images, ✓/✗ and reused `DIR` in `help output`; diagnostics, `suspected_loss`, retry and `robots.txt` in `help diagnostics`; text pages in `help text-pages`), unparametrised once moved. New tests: `help` and `help page` equal their `--help`; an unknown name exits 2 listing the topics; every topic the root help names exists; each command points to every topic that applies to it; no topic shares a command's name. `TestSkill` reads the code table from `help diagnostics` and checks that the skill names `webharvest help diagnostics`.
6. **A line cap on layer 1.** Measured with `COLUMNS=80`; the number is a constant in `tests/test_cli.py` beside `TestHelp` (the test that applies it, as `scripts/test.sh` holds the coverage threshold); the rule lives in `docs/contributors/cli.md` without the number: layer 1 has a cap, it is only ever lowered, raising it needs the human's approval in the same commit that adds the text, and text that does not fit goes to a topic. **Tight (the human's choice, option A):** the rewritten help's measured length rounded up to the next ten, recorded in the slice's Answer, so each slice that adds a flag raises it visibly. Topics have no cap. `AGENTS.md` is unchanged on this point: it already sends readers to `cli.md` for the CLI's rules.
7. **Implementation.** A slice of its own, AFK and unblocked: [Help topics and a short `--help`](43-help-topics.md). The skill, `docs/contributors/cli.md` and `AGENTS.md`'s owner line change in the same commit. **No `BREAKING CHANGE:` footer** (the human): the contract does not change, only where its text is printed.
