# Pages whose content is a discussion (Discourse, Hacker News, Lobsters)

Type: grilling (HITL)
Status: open
Blocked by: —
Label: wayfinder:grilling

> Opened on 2026-12-23 by the human, after [A render that loses what the static page had](../../harvester-v2/issues/55-render-worse-than-static.md). Their impression, to be tested here: pages where the comments are a fundamental part need a special treatment.

## Question

Does webharvest treat a page whose content is a discussion (a forum thread, a link aggregator's comments) in a way of its own, and which: what must its Markdown keep, where is the discussion read from, and what is the agent told when it is not whole?

In an article, losing the comments costs little. In these pages the comments are the source, and a claim is worth who said it, when, and what it answers.

Read first: `CONTEXT.md` (there is no term for these pages yet); the Answer of [55](../../harvester-v2/issues/55-render-worse-than-static.md), "Left out"; [harvester-v2's map](../../harvester-v2/map.md), Notes, "Discovery" (platform adapters only when a generic mechanism fails); [Markdown alternates](36-markdown-alternates.md), the same question of reading a better version of a page than its HTML; [Access options](../../harvester-v2/issues/20-access-options.md) (`robots.txt`).

## Facts

Checked on 2026-12-23 with webharvest `0.2.0a1` plus the fix of 55, one page per site. They are single cases, not a survey.

| | Discourse (`discuss.ai.google.dev/t/x/200671`, 22 posts) | Hacker News (`item?id=8863`, 71 comments) | Lobsters |
| --- | --- | --- | --- |
| Result | `harvested`, no diagnostic | `harvested`, no diagnostic | `skipped`, `robots_disallowed` |
| Text | 20 posts of 22; the last two are in `?page=2`, linked as "next page →" | the text of the 71 comments | — |
| Author and date | yes, as loose lines around each post | yes, inside the cells | — |
| Who answers whom | not in the served HTML; only the JSON has it (`reply_to_post_number`, set on 6 of its 20 posts) | mostly lost: the depth is an `indent` attribute (0 to 4 here); 39 comments keep a "parent" link | — |
| Readable | yes | no: nested layout tables, 18 lines in all, the longest of 51,382 characters | — |

- **Nothing tells the agent.** Neither the two missing posts nor the illegible table gives a diagnostic. The loss detector compares with the page it was given, which holds no more.
- **Other sources of the same discussion**:
  - Discourse, `/raw/<id>`: a text page webharvest harvests today, with the 22 posts, each headed `author | date | #number`. It has no title in the frontmatter. `/t/<id>.json` gives 20 posts and the ids of the 22.
  - Hacker News: its API (`hacker-news.firebaseio.com/v0/item/<id>.json`) gives one item and the ids of its children, so a request per comment. Algolia's (`hn.algolia.com/api/v1/items/<id>`) gives the 71 comments nested, in one request. Both are JSON, which webharvest does not process.
  - Whether a very long Discourse thread is whole in `/raw/<id>`: **(unverified)**.
- **Lobsters forbids it.** Its `robots.txt` has `Disallow: /` for every agent but seven search engines and archivers, and `Content-Signal: ai-input=no, ai-train=no, search=yes` for those. webharvest obeys the first and does not read the second. The skill allows an archived copy of a page `robots.txt` forbids.
- **Hacker News** asks for `Crawl-delay: 30`; webharvest honours 10 s at most (`MAX_CRAWL_DELAY_S` in `polite.py`). It matters if a discussion takes several requests.
- **The corpus** has the Discourse thread of 55 and two blogs with comments (pattern `comment-metadata`: Pyrseas, depesz), which webharvest passes. It has no Hacker News page and no thread in several pages.

## To settle, with the human

1. **What an ingestion needs from a discussion.** Every comment, or those that carry evidence? Author, date, permalink and the comment answered, for each one? Take one real source of the wiki as the example.
2. **Which pages.** Only these platforms, any page made of comments, or also an article with a long comment section? How one is recognised.
3. **Where the treatment lives.** Options, none chosen:
   - guidance in the skill only: `/raw/<id>` on Discourse, the next page as another URL;
   - generic rules in the extraction: layout tables undone, depth kept as nesting, `rel="next"` followed or reported;
   - an adapter per platform, over its raw text or its API: more faithful, more to maintain, and JSON as an input.
4. **What is said when the discussion is not whole**: a diagnostic for a page with a `rel="next"`, or nothing. It is output contract.
5. **Lobsters.** Leave it skipped, or its archived copy with `--wayback`, given what its `Content-Signal` says about AI input. `robots.txt` is not up for evasion.

Two parts may not need the special treatment and could leave this ticket on their own: layout tables, which break any old page and not only Hacker News, and paginated pages, which articles have too.

Done when the Answer says which pages count, what their Markdown must keep, where the treatment lives and what is reported, with the corpus cases to add, and opens the tickets that implement it (or rules it out with a revisit trigger).
