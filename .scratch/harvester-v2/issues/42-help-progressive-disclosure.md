# Progressive disclosure for `--help`

Type: grilling
Status: open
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
