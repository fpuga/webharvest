# A render that loses what the static page had (`<noscript>`, Discourse)

Type: task (AFK)
Status: open
Blocked by: —
Label: wayfinder:task

> Opened on 2026-12-22 while researching for [51](51-migrate-deep-research.md): two forum threads came back incomplete.

## Question

Stop `--render auto` from replacing a complete static page with a poorer render when the content is served inside `<noscript>`.

Read first: `src/webharvest/escalation.py`, `visible_text` in `src/webharvest/dom.py`, and [29](29-render-escalation.md).

Facts (webharvest `0.2.0a1`, 2026-12-22, `https://discuss.ai.google.dev/t/subagent-reasoning-level/189378`, a Discourse thread of five posts):

- `--render auto`: `harvested`, `rendered` with "near-empty main content 0 characters of text; waited for network still busy 10 s after load". The Markdown has the headers of posts 4 and 5 without their text, plus interface noise. No `suspected_loss`: the detector compares with the render's DOM, which lacks the text too.
- `--render never`: `harvested`, no diagnostic, and the text searched for in each of the five posts is there.
- The served HTML holds the whole thread inside `<noscript>` (22,830 characters). `visible_text` leaves `<noscript>` out, so the near-empty signal reads 0 characters, while the extractor converts the content.
- A second thread of the same site, `…/200671`, was rendered for the same reason; its loss was not checked. The threads' `/raw/<id>` URLs are complete text pages.

To decide in the ticket, with corpus evidence: the signal counting what the extractor would keep, `<noscript>` included, or the static content being kept when the render has less text. Any change must keep firing on pages whose `<noscript>` only says "enable JavaScript".

Done when a corpus case or reduced fixture of this shape is harvested whole under `auto`, no other `bench verify` outcome gets worse, and `--help` and the skill still say what happens.
