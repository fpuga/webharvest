# Contributor docs and code comments that go stale

Type: grilling (HITL)
Status: open
Blocked by: —
Label: wayfinder:grilling

> Opened on 2026-12-20 by the human, after a grilling session that removed the module map table from `docs/contributors/architecture.md` (commits `09fbdc3` and `09cdba4`). The table copied what each module's docstring said: prettier realigned every row when one grew, so parallel branches conflicted on the whole table, and `lint.sh` checked only the names, so a row could describe what its module no longer did. The first line of each module's docstring is now the map (`python-code-guidelines.md`, "Module docstrings are the module map"). `src/` and `tests/` no longer cite tickets, and `lint.sh` fails on a ticket reference there ("Reasons in the code, decisions in ADRs"). These three points stayed out of that change.

## Question

For each point: decide now, or leave it with a revisit trigger in the map's "Not yet specified"?

### 1. The rest of `architecture.md` names code

The seam, the per-page flow, the crawl, the extraction pipeline and the ports table name functions, classes and exceptions (`render_reason`, `UnusableRenderError.static_kept`, `Rendered.as_response`…). This is the same kind of copy the module map was.

Facts (checked 2026-12-20):

- 124 distinct backticked identifiers in the document. All of them exist today: 115 in `src/webharvest/`, and 9 in `tests/` or `bench/` (the fakes, `KeepSources`, `SnapshotRenderer`, `SubprocessConverter`, `HTMD`, `Xberg`). Checked by grepping each identifier's last dotted part as a whole word.
- The document has 56 non-empty lines, and 24 commits touched it (`git log -- docs/contributors/architecture.md`). Until `09cdba4`, most of the changed lines were rows of the table: 265 of 358.

Options:

- **(a)** Keep it as it is. The prose explains how the pieces fit, which the code does not tell.
- **(b)** Add a `lint.sh` check that every backticked identifier still exists in `src/`, `tests/` or `bench/`. This is cheap, and it catches a rename, not a change of meaning.
- **(c)** Rewrite the prose around concepts and point to the docstrings for the names.

Suggested trigger, if not decided now: an identifier named in the document disappears from the code without the document following, or two parallel branches conflict on its prose.

### 2. Where the ticket-citing habit comes from

The 66 references removed from `src/` and `tests/` were written by agents working from tickets. 28 tickets of this map start with a "Read first:" line that lists other tickets. `lint.sh` now stops the habit at the gate. Is a note at the source still worth it, for example in `docs/agents/issue-tracker.md` or in the ticket template a skill uses?

Suggested trigger, if not decided now: `lint.sh` fails on ticket references in several sessions.

### 3. Ticket references outside `src/` and `tests/`

- `bench/` cites tickets in 7 lines of Python, in `bench/configs.py`, `bench/model.py`, `bench/extractors/pipeline.py` and `bench/extractors/python_libs.py` (`grep -rnE --include='*.py' '[Tt]ickets? [0-9]+' bench corpus`). `corpus/` cites none.
- `ruff.toml` cites ticket 17 in a comment, and ticket 10 by its file path.
- Should `lint.sh`'s grep also cover `bench/`, `corpus/` and the config files, with those references removed in the same commit? Or are `bench/` and `corpus/` dev tools whose ties to dated tickets are fine, as `bench/RESULTS.md`'s are?

Done when each point has either a decision applied, or a revisit trigger written in the map's "Not yet specified", and the map's Decisions so far has a line for this ticket.
