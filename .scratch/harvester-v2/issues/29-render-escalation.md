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

**2026-12-18, from [ticket 35](35-text-pages.md).** A text page is never rendered, also with `--render always` ([34](34-plain-text-markdown.md), decision 5: the gate decides on the real HTTP response). `harvest._extract` returns `passthrough(…)` for a text type before `parse`; put the render and the escalation on the HTML branch, and add the test 35 could not write while `renderer` was `None`: with `--render always`, a `text/plain` page is harvested as `passthrough(text/plain)` and the renderer gets no call.

**2026-12-18, from [Access options](20-access-options.md).** Values decided there, all constants with no flag or variable, kept out of `--help` (its decision 1):

- `ChromeRenderer` sends `fetch.USER_AGENT`, not headless Chrome's own (`HeadlessChrome`).
- **45 s per render**, from navigation to the DOM taken, Chrome's start-up not counted; a constant in `render.py`; on expiry `render_error` with the number in its `detail`.
- The render's **navigation waits for the host's 1 s interval** like any request ([30](30-politeness-robots.md)); the subresources Chrome loads are not throttled.
- To weigh when choosing the wait condition: with `networkidle`, a page that never goes quiet (analytics, long-polling) reaches 45 s and ends in `render_error` with its content loaded. 04's `render_error` on a wait timeout is not reopened.
- `--help` is getting a layout of its own in [Progressive disclosure for `--help`](42-help-progressive-disclosure.md); ideally settled before this slice adds `--render`'s text, though it does not block it.

**2026-12-18, from [Progressive disclosure for `--help`](42-help-progressive-disclosure.md).** Once [Help topics and a short `--help`](43-help-topics.md) lands, `--help` has two layers: a short `--help` per command, with a line cap measured at 80 columns, and `webharvest help <topic>` (`output`, `diagnostics`, `text-pages`). Land after it. This slice's flags and configuration rows go in its command's `--help`, raising the cap in the same commit with the human's approval (42, decision 6); what it adds for reading a result (new diagnostic codes, frontmatter fields) goes to `webharvest help diagnostics` or `webharvest help output`, a new topic only when the case asks for one (42, decision 2).
