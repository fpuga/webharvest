# Feedback from users beyond the author

Type: grilling (HITL)
Status: open
Blocked by: —
Label: wayfinder:grilling

> Opened on 2026-12-21 by the human, from [Revisit triggers from consumer runs](../../harvester-v2/issues/46-consumer-revisit-triggers.md).

## Question

When webharvest is stable enough and has users other than its author's agents, how does their feedback reach the project, and which of 46's decisions change?

46 decided, for the prototype: consumer agents write silently into their own repo's friction log (or the final report), with the fields an issue would carry; the human's maintenance session brings the entries here through a skill ([48](../../harvester-v2/issues/48-friction-intake-skill.md)); no GitHub issues. That works only while every user is the author.

To settle, with what 46 weighed (2026-12-21: interruption, privacy of consumer repos and URLs, context for matching, a second tracker, noise):

- GitHub Issues as the inbox: templates with 46's fields, labels for the revisit triggers, who triages.
- Whether the tracker itself moves from `.scratch/` to GitHub, and what happens to the triggers in the map's fog.
- What the shipped skill tells agents then: still a local log, a drafted issue the human approves, or both; the privacy rule for URLs and content from private repos.
- The trigger for this ticket: the first user who is not the author, or a release (this map's destination).

## Comments

**2026-12-22, from the human.** `README.md` now invites whoever uses webharvest to open a GitHub issue with the problems its skill notes. The person opens it, never the agent: `skills/webharvest/SKILL.md` step 6 is unchanged. Still to settle here: templates, triage, and whether the tracker moves.
