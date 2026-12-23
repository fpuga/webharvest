# A render that loses what the static page had (`<noscript>`, Discourse)

Type: task (AFK)
Status: resolved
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

## Answer

Resolved on 2026-12-23. The near-empty signal now also counts the `<noscript>` text, which the converter keeps: a main content with 1000 characters of it or more (`MIN_NOSCRIPT_CHARS` in `escalation.py`, read with the new `dom.noscript_text`) is not near-empty, so the page is not rendered. Written test-first.

**Reproduced** on 2026-12-23 with `0.2.0a1`, before the change. Both threads were `rendered` with "near-empty main content 0 characters of text; waited for network still busy 10 s after load", without `suspected_loss`:

- `…/189378`: the render lacks the text of posts 4 and 5 of 5; `--render never` has the five.
- `…/200671`, not checked until now: it loses more. The render has the text of post 1 only; the static page has 20 posts.

### The two options, measured

Static page against render, on the only pages with a saved render where a signal fires, plus `…/200671` (DOM saved outside the corpus). Words are runs of four or more letters in the Markdown.

| Page | Better | Visible + `<noscript>` text, static | Markdown characters | Words | Static words found in the render |
| --- | --- | --- | --- | --- | --- |
| redgate-pgcompare-pricing | render | 1477 + 0 | 3102 → 2826 | 155 → 147 | 0.95 |
| `…/189378` | static | 0 + 4437 | 6822 → 10044 | 450 → 403 | 0.72 |
| `…/200671` | static | 0 + 26153 | 33068 → 8627 | 2539 → 580 | 0.57 |

- **Chosen: the signal counts `<noscript>`.** On the 38 HTML pages captured before, the text of a `<noscript>` in the main content is 0 to 157 characters, always a notice (AWS WAF's is the longest); in the two threads it is 4437 and 26153. No other page's signals change.
- **Rejected: keeping the static content when the render has less text.** It breaks the case renders exist for: pgCompare's render, the one with the prices, has fewer characters and fewer words than its "Loading price" page. By characters it also keeps the wrong version of `…/189378`, whose render is longer because of interface text. Only the share of static words the render keeps tells the three apart, with a threshold that would rest on three pages; and it would still pay a render of 10 s or more per page, a second extraction, and a new meaning for a diagnostic (a usable render discarded), which is output contract.

**The limit, 1000 and not the visible text's 200.** AWS WAF's notice is already at 157, and a notice in several languages would pass 200; a page taken for complete because of its notice would be harvested empty of content and without a diagnostic. In the other direction little is lost: the threads carry 800 to 1000 characters besides their posts (related topics, dates), so only a thread of a few words stays under it. The `<noscript>` text is measured apart, not added to the visible text, so a notice never tips a shell over the 200.

**Not changed.** `visible_text` and `visible_strings` are as they were, so the main content's share, the other two signals and the loss detector's text coverage give the same results. `--help`, `webharvest help`, the skill and `architecture.md` stay true: they say a page is rendered when it looks needed, and leave the signals to the code.

### Corpus and bench

- New case `google-ai-forum-noscript-thread` (`…/189378`, pattern `noscript-content`), with its rendered DOM. `webharvest@replay`: 3/6 before the change, 6/6 after. Reduced fixture: `tests/fixtures/noscript-content/discourse-thread.html`.
- `results.json` regenerated because the corpus has one case more. The 1158 records of the other cases are identical; the 33 new ones are this case's, one per config. The totals in `RESULTS.md` move only by them, and its timings are this run's. The `@rendered` configs score 3/6 or 4/6 on it by design: they are given the poorer render.

**Verified** on 2026-12-23: default suite (1423 tests, 100 % coverage), `lint.sh`, `bench verify`, and a live harvest of both threads with `--render auto`: no diagnostic, bodies identical to those of `--render never`, and every word of four or more letters of the 5 and 20 posts served is in the Markdown.

### Left out

- **Long threads are paginated.** Discourse serves 20 posts per page: `…/200671` has 22, and the last two are in `?page=2`, another URL, which the Markdown links as "next page →". `--render never` gives the same. Not fetched.
- **An empty SPA root beside a full `<noscript>`** still renders the page: the second signal does not look at `<noscript>`. No case in the corpus.
- **The loss detector's text coverage leaves `<noscript>` out**, so on these pages only its counts (headings, lists, images, rows, code) would report a loss. It was already so with `--render never`.

### Changes the ticket did not ask for

- `corpus/capture.py --har` waits as `ChromeRenderer` does: `load`, then the network idle or 10 s. Before, it waited 45 s for a network that never goes idle on Discourse, and saved no `rendered.html`; without it the new case would have passed with the bug.

## Comments

**2026-12-23, code review of the three commits.** Two axes (standards, spec). The standards findings are fixed and folded into the original commits:

- `corpus/capture.py --har` had its own copy of `ChromeRenderer`'s wait, which had drifted: it did not stop the page's loading before reading the DOM, nor count the time already spent. Both now call `chrome.settled_dom` (the human's decision), so `wait_condition` says "network idle", not "networkidle"; the snapshots captured before keep the old word.
- The capture's render also sends webharvest's `Accept-Language` (the human's decision; the gap predates this ticket). The saved renders were not recaptured.
- `corpus/capture.py` follows the rule of `bench/`'s plumbing in `docs/contributors/testing.md`: no tests of its own (the human's decision). Probe: `capture_har` against a local server, with a quiet page (1.0 s, "network idle"), one that polls and one that starts a navigation to a host that does not answer (10.5 s each, "network still busy 10 s after load"); the three saved their `rendered.html`.
- Facts that the new corpus case made stale: the docstring of `MIN_MAIN_CONTENT_CHARS`, the intro of `corpus/README.md` and the first line of `dom.py`.

Verified again: the default suite (1423 tests, 100 % coverage), `lint.sh` and `bench verify`.

Not changed, from the spec axis: a `<noscript>` thread under `MIN_NOSCRIPT_CHARS` is still rendered. The fixture cut to three posts without its related topics has 632 characters, so "only a thread of a few words stays under it" holds for the two threads measured, not for every site.
