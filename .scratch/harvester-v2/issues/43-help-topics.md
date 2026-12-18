# Help topics and a short `--help`

Type: task (AFK)
Status: resolved
Blocked by: 42
Label: wayfinder:task

> Opened on 2026-12-18 by [Progressive disclosure for `--help`](42-help-progressive-disclosure.md), whose Answer fixes every decision this slice implements. Do it before [Render and escalation](29-render-escalation.md), [Crawl and discovery](31-crawl-discovery.md) and [Wayback](32-wayback.md) add their text to `--help`.

## Question

Split webharvest's manual into a short `--help` per command and `webharvest help <topic>`, as [42](42-help-progressive-disclosure.md)'s Answer decides.

Read first: `.scratch/harvester-v2/map.md`; the Answer of [42](42-help-progressive-disclosure.md) (decisions 1–7) and its [research note](../research/42-help-progressive-disclosure.md); `docs/contributors/cli.md`; `docs/contributors/testing.md`; the help constants in `src/webharvest/cli.py`; `TestHelp` and `TestSkill` in `tests/test_cli.py`; `skills/webharvest/SKILL.md`.

Scope:

- `cli.py`: the short `webharvest --help` and `webharvest page --help` (42, decision 2, with the two examples); the `help` subcommand and the topics `output`, `diagnostics`, `text-pages` (decision 4). Move the text, don't rewrite the contract: every fact `--help` documents today is still documented, in exactly one place. If a topic's text belongs in a module of its own rather than in `cli.py`, follow `docs/contributors/architecture.md` (and update its module map).
- Tests (decision 5): each `TestHelp` assertion follows its text; the new interface and pointer tests; `TestSkill` against `help diagnostics`; the layer-1 line cap with `COLUMNS=80` (decision 6), its value the measured length rounded up to the next ten, recorded in this ticket's Answer.
- In the same commit: `docs/contributors/cli.md` ("Help is the manual": the two layers, the cap rule without its number, where topics live); `AGENTS.md`'s owner line and "Not yours to change" line name `--help` and `webharvest help <topic>`; the skill (its lines on what `--help` owns, the text-page and diagnostics pointers, and the cue to read `webharvest help diagnostics` when a run was not clean). Check every other mention of `--help` in `docs/`, `README.md` and the skill.
- No `BREAKING CHANGE:` footer (42, decision 7).

Done when `webharvest help <topic>` works as decided, both layer-1 helps fit their caps, `./scripts/lint.sh` and `./scripts/test.sh` pass, the Answer records the measured sizes (before and after) and the caps, and the map's Decisions so far has a line for it.

## Answer

Resolved on 2026-12-18, test-first (`/tdd`, at the `cli` seam: `cli.main([...])` with `capsys`, the tests 42's decision 5 lists), as 42's Answer decides; no decision reopened.

### Sizes, measured with `COLUMNS=80 uv run webharvest … | wc -lw`

| Help                         | Before (`1625c21`)    | After                 | Cap |
| ---------------------------- | --------------------- | --------------------- | --- |
| `webharvest --help`          | 120 lines / 904 words | 29 lines / 170 words  | 30  |
| `webharvest page --help`     | 124 lines / 930 words | 52 lines / 311 words  | 60  |
| `webharvest help output`      | —                     | 47 lines / 395 words  | —   |
| `webharvest help diagnostics` | —                     | 33 lines / 253 words  | —   |
| `webharvest help text-pages`  | —                     | 8 lines / 90 words    | —   |

The caps follow 42's decision 6 (the measured length rounded up to the next ten), proposed when `page --help` measured 53 lines and approved by the human as 30 and 60; the code review then removed one line from `page --help` (52 still rounds up to 60) and added one to `webharvest --help` (29, within 30). They are `HELP_MAX_LINES` in `tests/test_cli.py`, applied by `TestHelp.test_fits_its_line_cap_at_80_columns`. No line of any help or topic is wider than 80 columns.

### What was built

- **`help_topics.py`** (new, pure, in the module map): `Topic(name, when_to_read, text)` and `TOPICS`, the three topics of decision 2 with today's text moved, not rewritten. The text-page rules left `<slug>.md`'s entry for their own topic, which `output` points to.
- **`cli.py`**: the `help [COMMAND|TOPIC]` subcommand. `help` and `help <command>` print the parser's own help, so they equal `--help` by construction; a topic prints its text; an unknown name exits 2 with `unknown help topic '<name>'; commands: …; topics: …` on stderr. `help` does no I/O and has only argparse's `-h`. The command parsers reach it as `commands.choices`, so a new command (`crawl`) is found by `help` without a second list. Layer 1 as decided: the root lists commands, topics with when to read them, and exit codes; `page --help` keeps usage, options and configuration, gets what `DIR` holds in three lines, the order to look at a result, the exit codes, the topics as `webharvest help <topic>` lines, and two examples (`example.com`, RFC 2606). The topic lists are generated from `TOPICS`.
- **Tests**: every `TestHelp` assertion moved to its layer, unparametrised (the exit codes stay in both layer-1 helps; the binary-body fact went with the diagnostics table, where the text says it); `TestHelpCommand` covers decision 5's new tests; `TestSkill` reads the table from `help diagnostics` and checks the skill names `webharvest help diagnostics`.
- **Docs in the same commit**: `docs/contributors/cli.md` ("Help is the manual": the two layers, where topics live, the cap rule without its number, which test applies it; the output-format paragraph points to the topics); `AGENTS.md` (project context, "Not yours to change" and the owners line name `webharvest help <topic>`); the skill (what the help owns, `help text-pages` and `help output` pointers, and the cue to read `webharvest help diagnostics` when a run was not clean); `README.md`; `docs/contributors/architecture.md`; `corpus/README.md` (found by the review: the diagnostic codes' owner).
- No `BREAKING CHANGE:` footer (decision 7).

### Wording that changed, same facts

- Exit code 2 says "the output directory not writable" instead of "DIR not writable": the root help no longer defines `DIR`.
- The root's "Options shared by the commands go after the command" plus its example became "A command's options, --log-level included, go after the command": decision 2 wants no example in the root, and `help` takes no `--log-level`.
- Four rows of the diagnostics table and one of `<slug>.md` were rewrapped to fit 80 columns (they were 81–84 wide).

### Code review (2026-12-18, `/code-review`, two axes)

No hard violation and no lost fact. Fixed: the two topic lists built by one `_topic_list`; `args.commands` → `args.command_parsers` from `commands.choices` (no hand-kept list); `Topic.when` → `when_to_read`; the module docstring links ownership to `AGENTS.md` instead of restating it; "rewritten after each page" left `page --help` (it is `help output`'s); the root's shared-options line no longer implies `help` takes them; a comment on the argparse layout one test parses; `corpus/README.md`'s stale owner. Kept: the topic and command names written out in the tests (an independent source, not `TOPICS` itself); the topic lookup in `cli.py`. Kept and flagged to the human: the new `cli.md` rule that help text is hand-wrapped within 80 columns, not decided in 42 but in the contributors' docs this repo's agent owns. Then, asked by the human to fix the most important finding left: the exit codes are headed `exit codes of a harvest:` in both layer-1 helps, and the root help adds `help exits 0, or 2 for a name that is neither a command nor a topic.` (the Standards axis: the block described only harvests, while `help` is a command too).

### Second code review (2026-12-18, `/code-review` against `1625c21`, two axes)

No hard violation and no lost fact; the sizes and caps above re-measured as recorded. Fixed, as the human asked (the "not asked for" items were accepted as they are):

- Standards: the root help's options line became "The options of a harvest command, --log-level included, go after it." (approved by the human: `help` takes no `--log-level`), and the `cli.py` comment and `cli.md`'s parent-parser rule say the same; `cli.md` no longer states `help`'s exit code (the root help owns it); `build_parsers()` returns `Parsers(root, commands)` instead of passing the command parsers through `args`; `help_topics.find_topic(name)` replaces the lookup dict in `cli.py`; the tests name the commands and topics once (`COMMANDS`, `TOPIC_NAMES`) and the exit-code test takes the layer-1 helps from `HELP_MAX_LINES`.
- Spec: the unknown-name test checks the whole error line (its `"help"` check could not fail); new tests for `help output`'s pointer to `webharvest help text-pages` and for the root's options line; the `--help` mentions that meant a command's help name it (`docs/contributors/cli.md`, `docs/contributors/python-code-guidelines.md`, `README.md`).
