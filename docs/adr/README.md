# Architecture decision records

Decisions that are hard to reverse, one file each: `NNNN-short-slug.md`, numbered from `0001`.

Write one when a decision is hard to reverse, surprising without its context, and the result of a real trade-off. Smaller decisions live in the ticket that took them, under `.scratch/`.

Each record has:

- **Status**: proposed, accepted, or superseded by `NNNN`.
- **Context**: the forces at play, with how each fact was verified.
- **Decision**: what was decided, in one or two sentences, then the details.
- **Consequences**: what becomes easier, what becomes harder, and what would make us revisit it.

A superseded record stays; the new one links to it.

A record is dated: once accepted, only its **Status** changes. It holds the decision and its reasons. Details that move with the code (module lists, signatures, flows) are owned by [architecture](../contributors/architecture.md), and the record says that its own copy is the design as of its date. When a ticket changes an accepted record's _decision_, not a detail, it writes a new record that supersedes it. There are no amendments appended to a record: the history of the details is in git and in the tickets.
