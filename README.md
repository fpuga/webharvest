# webharvest

Faithful web-to-Markdown harvesting CLI for LLM-wiki research agents: turns URLs and documentation trees into Markdown without silent content loss, and reports *why* a page could not be harvested (HTTP status, WAF/challenge, JS-rendered content, detected extraction loss).

> Status: charting. The way to v2 is planned in [`.scratch/harvester-v2/map.md`](.scratch/harvester-v2/map.md).

## Consumers

- `~/development/try/llm-wiki/database-diff-tools` (replaces `scripts/harvest_web.py`)
- `~/.claude/skills/deep-research` (replaces its own `scripts/harvest_web.py` copy)

## Agent skills

- Issue tracker: local markdown under `.scratch/` — see `docs/agents/issue-tracker.md`.
- Triage labels: see `docs/agents/triage-labels.md`.
