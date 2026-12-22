# Migrate database-diff-tools to webharvest

Type: task (HITL)
Status: resolved
Blocked by: 41, 46, 48
Label: wayfinder:task

> Opened and claimed on 2026-12-22 by the human, from the map's fog "Consumer migration". First of two consumer tickets; the other is [51](51-migrate-deep-research.md). The human authorised changes to `database-diff-tools`, on a branch of its own, for this ticket: `AGENTS.md` here otherwise makes it read only.

## Question

Replace `scripts/harvest_web.py` in `database-diff-tools` with the `webharvest` CLI and its two skills, and say what each of its harvesting friction notes looks like when webharvest runs on the same URLs.

Read first: `.scratch/harvester-v2/map.md`; the Answers of [41](41-reused-output-dir.md) (one new `DIR` per call), [46](46-consumer-revisit-triggers.md) and [48](48-friction-intake-skill.md) (where notes go and how they come back); `skills/webharvest/SKILL.md`; and, in the consumer, `AGENTS.md`, `.agents/skills/harness-evolve/SKILL.md` and `meta/friction-log.md`.

Scope, following the consumer's `harness-evolve` (a read-only Phase 1 that ends in a proposal, then the human's approval), limited to web harvesting:

- Delete `scripts/harvest_web.py`; update the structure and script list of the consumer's `AGENTS.md`.
- `wiki-ingest` (`SKILL.md`, `references/tool.md`, `references/article.md`): link the `webharvest` skill instead of copying its manual, with a new `--out-dir` per call. Decide which manual steps are no longer needed (raw HTML, JSON-LD, images, `\xa0`, anchors) and which still are. Check that the `wiki-researcher` subagent gets what it needs to use the skill.
- `harness-evolve`: link the `webharvest-intake` skill, its steps 1–3 in the read-only Phase 1 and 4–5 after the approval gate.
- `meta/friction-log.md`: run webharvest on the URLs of every harvesting entry and give each a verdict (solved, partly, not) with what was observed. Nothing is proposed for deletion unchecked; what is not webharvest's, or not solved, stays.

## Limits

- `wiki-ingest` relies on harness-bound parts (`define_subagent`, `invoke_subagent`, `Model: "flash"`) that Claude Code does not have. Not solved here: the changes must hold for any harness. [51](51-migrate-deep-research.md) decides it for `deep-research`.
- `scripts/fetch_repo_meta.py` keeps its place and interface: another local repository calls it by absolute path ([52](52-other-local-repos.md), C).
- What webharvest gets wrong is recorded here as a ticket, a fog sentence or a Comment; its code does not change in this ticket.
- This repository is public: no private data and no name of the human's other local repositories.

Done when the consumer has no live reference to `harvest_web.py`, its checks pass (`uv run pytest`, `python3 scripts/build_wiki.py --check`), its changes are committed with the human's approval, and the Answer lists every change and everything learned, expected or not: [52](52-other-local-repos.md) goes through them one by one.

## Answer

Done on 2026-12-22 on the consumer's branch `improve-harvest`, commit `cf17d35`. The human approved the proposal whole. Checks: `uv run pytest` 16 passed, `build_wiki.py --check` clean, and `harvest_web` left only in the consumer's `wiki/log.md` (history), besides a note of the human's not committed yet.

### Changes in `database-diff-tools`

1. `scripts/harvest_web.py` deleted. It had no tests and nothing imported it.
2. `AGENTS.md`: the script leaves the structure and the list of scripts; harvesting names the `webharvest` skill; "Workspace Skills" presents the two global skills, which live outside `.agents/skills/`.
3. `wiki-ingest/SKILL.md`, the subagent's shared prompt: a rule to harvest with the `webharvest` skill, **read by path** (`~/.agents/skills/webharvest/SKILL.md`), with a new `--out-dir` per call (`web-01`, `web-02`…). It is there once, and both playbooks point to it.
4. Same prompt, rule 1: "read ONLY the playbook" became "the playbook, and not the other one". As written, it forbade reading the skill.
5. Same prompt, friction rule: the skill's step 6 says to append to the repository's friction log, but subagents run in parallel and only the coordinator writes it. Its notes now return in `FRICTION_NOTES`, with the `webharvest:` title and every field, and the coordinator copies them whole.
6. `wiki-ingest/SKILL.md`, coordinator: checks that the CLI and the skill exist before dispatching, since a subagent cannot ask the human to install them.
7. `references/tool.md`: the `harvest_web.py`, `trafilatura`, `scrape` and `html2text` recipes are gone; `docling` and `markitdown` stay for PDFs and office files. New: read the images of a matrix's cells before calling a feature absent.
8. `references/article.md`: the raw-HTML checklist became "From the harvest to the snapshot" (table below); the directory variant points to the skill for JavaScript pages.
9. `harness-evolve`: `webharvest:` entries go through `webharvest-intake`, steps 1–3 in Phase 1 and 4–5 after the approval gate, which now covers webharvest's clone too.
10. `wiki-backfill`: its subagents harvest web docs with the skill. Not in this ticket's scope; proposed and approved.
11. `meta/friction-log.md`: ten entries deleted, one narrowed (below); the rest untouched.

Manual steps, checked on seven blog posts:

| Step | Observed | Now |
| --- | --- | --- |
| JSON-LD, dates, byline | Right on PlanetScale, Bytebase and thebuild (`date_modified` included); enterprisecraftsmanship lacks the date its page shows | From the frontmatter; raw HTML only for a missing field |
| Dropped images | All kept, with alt | Rescue dropped; reading and describing them stays (the consumer keeps no image files) |
| `\xa0` | None in text or code; three left in link titles | Dropped |
| Code languages | Kept when the page declares them | By hand only when it does not |
| `#anchor` links | Point to the right page, but headings still link to themselves | Unlinking stays |
| Reader comments | Author, date, code and pingbacks present | Raw HTML dropped |

### The friction entries, run again

webharvest `0.2.0a1` at `8b3bfaa`, 2026-12-22.

| Entry | Verdict | Observed |
| --- | --- | --- |
| Red Gate | solved | `/sdc --render always`: 91 pages. `/sdc`, `/pgc` and `/msc` reach every page the wiki cites; `/sco` too, by sampling its sections, not by a whole crawl. Icon matrices as ✓/✗, prices by the automatic render. The PNG matrix is kept with no diagnostic ([39](../../after-prototype/issues/39-image-evidence.md)) |
| Devart | solved | 171 pages against about 7; lists and the editions matrix present; `ordering.html` shows prices only with `--render always` ([44](../../after-prototype/issues/44-escalation-corpus.md)) |
| pgmig | solved | 4 of 4 pages; the old "skips" were 404s |
| pg-diff | solved | "What's new" present |
| pgkit | solved | `dns_error` |
| Quest, ApexSQL | partly | `challenge` (AWS WAF); `--wayback` recovered 4 of 5, two of them on a second call after a 503 from archive.org; no capture of `support.quest.com/apexsql-diff`. Narrowed to its alternative sources, which are not webharvest's |
| Altova | solved | Check marks as images in their cells, without alt; tables from 2014 to 2026r2 |
| Idera, xSQL | solved | `http_error` 404 and `challenge` (Cloudflare); xSQL 59 pages harvested and 31 more discovered at `--max-pages 60` |
| Metadata, anchors | solved | But for self-linked headings |
| Images, languages, `\xa0` | solved | As above |
| WordPress comments (deferred) | solved | Both code blocks and the pingbacks |

### Recorded here

- [53](53-zero-width-permalinks.md): Docusaurus permalinks survive.
- The fog's "Metadata gaps": the missing date counts as a case.

### Learned, for [51](51-migrate-deep-research.md) and [52](52-other-local-repos.md)

- **Linking a skill is not enough when a prompt fences what the subagent reads.** Look for "read only…" and for rules that contradict the skill, such as who writes the friction log.
- **A path works where a skill name may not.** On the human's machine the global skill folders of the harnesses in use all point to `~/.agents/skills`, so one path serves them. Whether each harness loads project skills from `.agents/skills/` was not checked.
- **Rules that every subagent needs belong in the shared prompt**, not in each playbook.
- **Migrating shows which manual steps were extractor faults and which are editorial**: only the second kind stays.
- **A crawl's manifest lists what it discovered but did not fetch**, so a low `--max-pages` measures discovery. It sees one level only: on `/sco`, 14 cited pages looked missing until their section pages were opened.
- **A rendered crawl takes minutes** (171 Devart pages, 573 s): a consumer whose commands have a time limit runs it in the background.
- `scripts/fetch_repo_meta.py` did not change, so the call by absolute path (52's C) keeps working.
- Left as it was: `define_subagent`, `invoke_subagent` and `Model: "flash"` in `wiki-ingest` and `wiki-backfill`; 51 decides.

**Not verified**: a real `wiki-ingest` run with the new prompt, or a `harness-evolve` run with a real `webharvest:` entry.

## Comments

**2026-12-22, after the Answer.** Three commits it does not list, for [52](52-other-local-repos.md):

- `database-diff-tools` `fa18b5f`: its `README.md` names the webharvest CLI and skill as a prerequisite.
- `database-diff-tools` `a599391`: the human's note in `meta/inbox.md`, not part of this ticket.
- webharvest `bffa6cc`: `README.md` and `AGENTS.md` no longer mention `harvest_web.py`.

**2026-12-22, review.** Thirteen of the pages harvested again, with the results of the Answer; the Red Gate and Devart crawls, `--wayback` and xSQL were not repeated. Left open: `wiki-backfill` lacks the check for the CLI and the rule to copy `webharvest:` notes whole, and does not say which system prompt its subagents get; subagents have no rule for what the skill tells them to ask the human.
