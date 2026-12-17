# Render and escalation

Type: task (HITL decision first, then AFK)
Status: open
Blocked by: 24
Label: wayfinder:task

## Question

Add the `Renderer` port, the escalation signals and `--render`.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) "Render"; [Choose the extraction strategy](06-extraction-strategy.md) §7 and the 2026-12-13 comment of 04 (`rendered` detail); [Relevance of Simon Willison's tooling](09-simonw-tooling-relevance.md) (headless error mapping, HAR).

Scope:

- **First, with the human:** the headless runtime (Playwright for Python, Playwright via Node, or Chrome `--dump-dom`/CDP directly), the map's "Headless runtime choice" fog. Record it in this ticket's Answer, and as an ADR if it is hard to reverse.
- `render.py`: `Renderer` Protocol, `Rendered(final_url, http_status, html, waited_for)`, `RenderError(diagnostic)`, `ChromeRenderer` (navigation errors mapped to fetch codes; 4xx/5xx → `http_error`; otherwise `render_error`).
- `escalation.py`: `SignalKind`, `EscalationSignal(kind, evidence)`, `escalation_signals(dom, main_content)` with 06's three signals.
- `harvest`: static fetch always first, then render on `always` or on a signal under `auto`; gate and `parse` of the rendered result; `rendered` and `render_unavailable`.
- `cli.py`: `--render auto|always|never`, `WEBHARVEST_RENDER`, `WEBHARVEST_CHROME`; `always` without Chrome exits 2 before any network work.
- Tests: `FakeRenderer`; `ChromeRenderer` in `integration` against `pytest-httpserver`, skipped with a reason when Chrome is missing.
- Bench: `SnapshotRenderer` (serves `rendered.html`).

## Comments

**2026-12-16, from [ticket 37](37-code-docs-coherence.md).** `ChromeRenderer` is an adapter over a process: only `cli.py` builds it. Add `webharvest.render.ChromeRenderer` to ruff's `TID251` bans as `HttpxFetcher` is (`ruff.toml`), with the `noqa` on `cli.py`'s import line, and update `docs/contributors/architecture.md` (seam signature, per-page flow, ports table, module map) in the same commit.

**2026-12-17, from [ticket 38](38-skill-for-page.md).** Once 38 has written `skills/webharvest/SKILL.md`, this slice updates it in its own commit for what it adds (`--render`, the `rendered` and `render_unavailable` diagnostics, when an agent should force a render), as `AGENTS.md` requires when a change alters a documented fact. If this slice lands before 38, leave the skill to 38.
