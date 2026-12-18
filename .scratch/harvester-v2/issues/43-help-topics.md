# Help topics and a short `--help`

Type: task (AFK)
Status: open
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
