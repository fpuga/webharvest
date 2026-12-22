# Map: after the prototype

Label: `wayfinder:map`

## Destination

A published release of the tool that the prototype ([harvester-v2](../harvester-v2/map.md), `0.2.0a1`) became, once its use in the LLM-wiki pattern has shown what it needs: its name and scope revisited, an output contract stable enough to version, an install channel beyond a git URL, and upstream issues/PRs filed with per-item human approval. Opened on 2026-12-21 by the human's split of harvester-v2; to be sharpened when it is charted.

## Notes

- Opened by splitting [harvester-v2](../harvester-v2/map.md): the tickets moved here keep their numbers and point to harvester-v2's records; new tickets take the next number free in either effort (48 is harvester-v2's). Charting (the destination's grilling, whether execution is in scope) has not happened yet.
- **Upstream**: triage into clear bug / broadly useful improvement / niche (don't PR niche). Draft locally; publishing each issue/PR is a HITL task needing explicit per-item approval. Local workarounds never depend on upstream merges.
- Repo content in **English**. Skills to consult: `/grilling`, `/domain-modeling` for grilling tickets; `/research` or `/deep-research` for research; `/tdd` for implementation slices.

## Decisions so far

<!-- one line per resolved ticket: [title](issues/NN-slug.md) — gist -->

## Not yet specified

- **Upstream drafts & publication** — one draft + one HITL publish task per item surviving triage (07). Candidate outside the extractors: lxml's shared-parser dictionary inheritance ([ticket 17](../harvester-v2/issues/17-bench-lxml-thread-crash.md)).
- **Versioning and breaking changes after the prototype** — while webharvest is a prototype (`0.2.0a1`, 2026-12-21), contract changes take no `BREAKING CHANGE:` footer and no version bump ([08](../harvester-v2/issues/08-scaffolding-decisions.md)'s Comment). For a published release: when a change counts as breaking (flags, variables, exit codes, the manifest and frontmatter, diagnostic codes), how it is marked (footer, minor or major bump, a changelog), and whether deprecations are announced first.
- **Distribution channels** — PyPI (the classifier `Private :: Do Not Upload` blocks an upload today), and channels for the shipped skill beyond `install.sh`'s symlink: `npx skills add`, a Claude Code plugin marketplace, a wheel with `webharvest skill path`. Moved from harvester-v2's "Distribution" on 2026-12-21; the remote now exists. **Install channel for consumers**, moved from there on 2026-12-22 by the human: which way consumers install the CLI (`uv tool install git+https://github.com/fpuga/webharvest@<tag>`, `uvx --from …`, or editable from a clone) and how their agents get and update the skill (today `README.md`'s `curl` from `main`, or `install.sh`'s symlink from a clone; the CLI is pinned to a tag and the skill is not).
- **Name and scope** — the README warns that both may change once the LLM-wiki pattern's needs are better explored (the human, 2026-12-21).

## Out of scope

- Waiting for upstream merges — the map closes once approved issues/PRs are filed.
