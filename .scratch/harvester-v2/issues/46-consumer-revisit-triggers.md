# Revisit triggers from consumer runs

Type: grilling (HITL)
Status: resolved
Blocked by: —
Label: wayfinder:grilling

> Opened on 2026-12-20 by the human during [Crawl scope, order and discovery options](19-crawl-scope.md), when crawl resumption went to the fog with a revisit trigger: webharvest is run from other repos, so the agent that would see a trigger fire never reads where the trigger is written.

## Question

How does a revisit trigger, written in this repo, reach the agent that runs webharvest from another repo, and how does that agent's observation come back here?

Facts (checked 2026-12-20):

- Revisit triggers live only in this repo: in tickets' Answers (5 tickets carry a "revisit trigger" or a "**Trigger**", `grep -il`) and in the map's "Not yet specified".
- `skills/webharvest/SKILL.md` names none (0 matches for "trigger" or "friction").
- Precedent: `database-diff-tools/meta/friction-log.md`, a pending-only queue the agent appends to silently during content work and the human processes in `harness-evolve` sessions (resolved entries deleted, deferred ones moved to "Deferred (YAGNI)" with a "Revisit when"). v2's whole pain list came from it (map, Notes).
- No git remote and no issue tracker outside `.scratch/` (map, "Distribution").

Questions to settle:

1. **Where the agent writes the note**: the consumer repo's own friction log (webharvest's maintainers see it only when someone brings it here), a file in this repo (a consumer session writing into another repo), only the agent's final report to the human, or a mix.
2. **What the skill carries**: a copy of the triggers breaks "one topic, one owner"; the alternative is observable *symptoms* in the skill ("a crawl you had to repeat whole", "a login page harvested as content") with the trigger's owner staying the ticket or the map.
3. **How a note comes back**: who carries it into `.scratch/`, and how it is matched to the trigger it fires.
4. **What counts as friction to report** besides the recorded triggers (a wrong diagnostic, a page the agent had to fix by hand).

Done when the Answer fixes those four points, the skill's change is described (or made), and the map's Decisions so far has a line for it.

## Answer

Grilled with the human on 2026-12-21, one question at a time, right after webharvest was published on GitHub as an unstable prototype (`0.2.0a1`), which made GitHub Issues a possible channel. The human weighed issues against friction logs (interruption, privacy of consumer repos and URLs, context for matching, a second tracker, noise) and chose the friction log for now: no one else uses the tool.

1. **Where the agent writes the note**: silently, in the consumer repo's own friction log, in that log's format, with the fields an issue would carry (title `webharvest: …`; the task, `webharvest --version`, the exact command; the URL, its manifest record's `outcome`, `final_url`, `http_status` and diagnostics, the exit code; expected, got, done instead). A repo with no friction log: the agent's final report. Never into this repo, never a GitHub issue.
2. **What the skill carries**: observable symptoms, not the triggers; each trigger's owner stays the map's fog or its ticket.
3. **How a note comes back**: the consumer's maintenance session (`database-diff-tools`' `harness-evolve`) links a new skill of this repo that brings those entries here as concrete data or tickets in `.scratch/`, as `wiki-ingest` will link the `webharvest` skill. Matching an entry to its trigger happens in that skill. → [48](48-friction-intake-skill.md).
4. **What counts as friction** besides the symptoms of the triggers: a wrong diagnostic (or a clean page that was incomplete or another page), content got or fixed by hand, help or skill text that did not match or did not say what to do, a harvest that cost too much time or had to be repeated whole.

Made: `skills/webharvest/SKILL.md` step 6, "Note what webharvest got wrong" (symptoms, where, what); a note in `README.md` that no one else is known to use it and feedback comes from its own consumers' notes. Opened: [48](48-friction-intake-skill.md) (the intake skill, AFK) and, in after-prototype, [Feedback from users beyond the author](../../after-prototype/issues/49-feedback-beyond-the-author.md) (revisit these decisions, probably with GitHub, when there are other users). The consumer side (`harness-evolve` and `wiki-ingest` linking the skills) belongs to the consumer migration.

## Comments

**2026-12-20, from [Crawl and discovery](31-crawl-discovery.md).** The skill's crawl guidance carries symptoms, not triggers, as this ticket's question 2 proposes: "a crawl that brings back only a handful of pages from a large tree needs `--render always`" (19's revisit trigger for discovery without a render) and the `max_pages_reached` criterion (whose fog trigger is crawl resumption). New triggers written by 31, all in the map's "Not yet specified": sitemaps not read (gzipped, plain-text, or past `MAX_SITEMAPS`), and the crawl scope of a path whose last segment looks like a file (`/docs/v1.2`). None reaches a consumer agent yet.
