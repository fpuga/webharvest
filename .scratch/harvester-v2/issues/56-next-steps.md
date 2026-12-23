# Next steps: from the migrated consumers to closing this map

Type: task (HITL)
Status: open
Blocked by: —
Label: wayfinder:task

> Opened on 2026-12-22 at the end of a session, at the human's request, so that nothing pending is lost. It orders the work and holds what no other ticket holds; each linked ticket keeps its own detail.

## Where things stand

- `database-diff-tools` ([50](50-migrate-database-diff-tools.md)) and the `deep-research` skill ([51](51-migrate-deep-research.md)) use webharvest. All of it is committed; nothing was pushed in this session.
- The `deep-research` prompts were tested in Claude Code and in Antigravity (51's Comments).
- **Never run yet**: `wiki-ingest` and `wiki-backfill` with their new prompts, in either harness, and `harness-evolve` with a real `webharvest:` entry.

## Steps, in order

### 1. Real ingestions, in `database-diff-tools`

In a new session opened in that repository, on its branch `improve-harvest`. Claude Code and Antigravity both load its skills; use a different one for each ingestion, so that both are tested.

- [ ] **Atlas**: a tool with a repository, a website and documentation. Prompt:

  ```text
  /wiki-ingest Atlas: https://atlasgo.io/ (está en wiki/backlog.md; incluye su
  repositorio y su documentación).

  Al terminar, además del brief, dime:
  - si cada informe trajo SOURCES, QUESTIONS_FOR_HUMAN y FRICTION_NOTES;
  - cuántas llamadas a webharvest hicieron falta, con qué --out-dir, y cómo
    supiste qué página era de la web, de la documentación o del repo;
  - qué fricción se anotó en meta/friction-log.md.
  ```

- [ ] **The two PlanetScale articles on `schemadiff`** in its `wiki/backlog.md`: several articles of one author on one topic. Same three questions at the end.

Check in each run's log, not only in its report:

- The subagent read `researcher.md` first, then the `webharvest` skill, and harvested with webharvest.
- `SOURCES` tells the pages read from those only harvested or searched. Antigravity's test said "used" of both; a second case is a reason to reword that rule.
- Each `webharvest:` note reached the friction log whole.

`wiki-backfill` has no run of its own planned: check the same points the first time the human approves a backfill.

### 2. Bring the friction back

- [ ] Process the friction log with `harness-evolve` in `database-diff-tools`, which hands the `webharvest:` notes to `webharvest-intake`. It is also the first real test of both.
- [ ] Look at the map's "Not yet specified" for triggers that the ingestions fired.

### 3. Decide on composite sources

- [ ] [Harvesting composite sources and the output layout](18-composite-sources.md), with the evidence of step 1.

### 4. The human's other repositories

- [ ] [What the consumer migration means for the human's other repositories](52-other-local-repos.md). Its blockers are resolved. The question on where project skills live is answered in its Comments.

### 5. Close the map

- [ ] [A tier for the Chrome tests](45-chrome-test-tier.md) and [Contributor docs and code comments that go stale](47-docs-that-go-stale.md): resolve them or move them to `after-prototype`. Moving them is the agent's proposal; **the human has not decided**.
- [ ] Clean "Not yet specified": "Implementation slices" and "Consumer migration" have graduated. Move the patches that wait for a trigger to a place that outlives this map.
- [ ] Merge `improve-harvest` into `main` in `database-diff-tools`, if the human agrees; better after step 1.

### Any time

- [x] [A render that loses what the static page had](55-render-worse-than-static.md) (AFK) depends on no other step. Resolved on 2026-12-23.

## Decided: do not reopen by accident

By the human, on 2026-12-22, for the prompts of `deep-research`, `wiki-ingest` and `wiki-backfill`:

- They name no model or effort: subagents use the session's. The topic is [54](../../after-prototype/issues/54-subagent-model-and-effort.md).
- They do not check that webharvest is installed: it is a declared prerequisite.
- They have no rule against running other agents or tools.

Other repositories are read only until the human approves each change, and nothing is pushed without approval.

Done when every box is ticked or its step has been dropped by the human, with the reason here.
