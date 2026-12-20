# Choose the extraction strategy

Type: grilling
Status: resolved
Blocked by: 05, 15
Label: wayfinder:grilling

## Question

> Inputs from [Build the benchmark corpus](03-build-corpus.md):
>
> - Discovery must resolve relative links against the **final URL after redirects**. pgmig's "Zensical skips" were really 404s from `urljoin(seed_url, …)` after a 302 to `/en/latest/`, and its sitemap and canonical tags also point at 404s.
> - The JS-nav discovery cases are Scroll Viewport's lazy REST tree, Devart's inline `rawNavData` array (with a sitemap advertised in robots.txt) and HelpStudio's nested iframes.
> - Seen on the corpus but not yet scored: trafilatura 2.4.0 still fails on tick and matrix cells, div grids, link-only lists, trailing and collapsed sections, byline author and `dateModified`.

Given the benchmark results, what extraction strategy does v2 use? Options include: a single winning extractor; a cascade (A, then B if A fails); per-page multi-extractor runs with a loss detector (e.g. structural counts of `li`/`td`/`img`/headings in main content vs. Markdown) choosing or merging the best output; post-processing passes (JSON-LD metadata, `\xa0` normalisation, image placeholders, anchor rewriting); and when to escalate to headless rendering. Decide the default and the knobs exposed.

## Answer

Resolved on 2026-12-13 in a grilling + domain-modeling session with the human. Every figure comes from [`bench/RESULTS.md`](../../../bench/RESULTS.md) or `bench/results/results.json` as regenerated in this session (body-only unless stated); `uv run python -m bench verify` passes. Probes over the snapshots and the extracted Markdown ran from the session scratchpad and are not committed; their method and results are stated where used. No ADR: the converter is a swappable stage, and the seams ADR belongs to [12](12-package-seams.md).

### Bench changes made for this ticket

Agreed with the human before measuring. The new configs are appended, so C1–C25 keep their meaning; no previous row changed outcome except Percona under the main-content rule below.

- **C26 `scope-markdownify+pp@static`, C28 `…@rendered`**: the selector scope converted by markdownify 1.2.4 (markitdown's HTML engine) with `heading_style=ATX`, `keep_inline_images_in=["td", "th"]` and `code_language_callback` reading the `language-*`/`lang-*` class of the `<pre>` or its `<code>` (`code_language()`, tested).
- **C27 `scope-xberg+pp@static`, C29 `…@rendered`**: the same scope converted by html-to-markdown 3.24.0 (xberg).
- **C30 `scope-markdownify+meta+pp@static`**: C26's body plus the metadata reader prototype `bench/metadata.py` (14 tests).
- `scope()` moved from `bench/extractors/rust.py` to `bench/scope.py` (three converters share it) and gained the text-share rule (3 tests). `markdownify==1.2.4` added to the `bench` group.

### 1. Shape: one pipeline, one converter

No cascade, no multi-extractor voting. Between the two finalists of [05](05-run-benchmark.md), an oracle choosing the better output per page would have reached 102/112 and one choosing per assertion 103/112, against 98 (`scope-htmd+pp`) and 99 (`markitdown+pp`); the assertions both failed were JS rendering, the status gate, boilerplate and Crayon, which no combination of extractors fixes. Known failures get deterministic fixes inside the pipeline instead (below).

### 2. Converter: markdownify

| Config | Body | Cases passed | Rendered (6 HAR cases) |
| --- | --- | --- | --- |
| **C26 `scope-markdownify+pp@static`** | **102/112 (91 %)** | **22/29** | C28 21/21 |
| C16 `scope-htmd+pp@static` | 100/112 | 21/29 | C22 21/21 |
| C18 `markitdown+pp@static` | 99/112 | 20/29 | — |
| C27 `scope-xberg+pp@static` | 96/112 | 22/29 | C29 21/21 |

Why markdownify:

- **It ships as a light Python package** (`beautifulsoup4`, `soupsieve`). htmd-cli ships only as a binary built with `cargo`; markitdown pulls in `magika`, `onnxruntime`, `numpy`, `protobuf` and `requests` (`uv.lock`).
- **Its failures are fixed with public options**, measured: without the two options C26 scored 94 (Altova's 3 cell images, 3 code languages, 2 Percona), with them 100, and 102 with the main-content rule. Anything else can be fixed in our own subclass, without waiting for upstream.
- **markitdown's wrapper works against the contract**: its `convert_img` truncates `data:` URIs (04 saves them), it drops non-http links (`mailto:`), and it keeps images in cells only because its override still has the pre-1.x markdownify signature (reading of `markitdown/converters/_markdownify.py`), which a release could silently change.
- **xberg was rejected** for an opaque silent loss: it drops everything inside a `<form>` (`<body><form><p>Hello world</p></form></body>` → `''`), so the ASP.NET ApexSQL page came out as 0 characters with no error.

### 3. The pipeline

1. **Gate** on status and challenge ([04](04-output-contract.md)): a 4xx/5xx or challenge body is never extracted.
2. **Escalation check** on the static DOM (§7); a render replaces the DOM, and every later stage runs on it.
3. **Pre-pass** on the whole page (§4).
4. **Main content** (§5), the term now in `CONTEXT.md`.
5. **Body images** on the main-content DOM: `data:` images decoded to `<slug>.images/` and `src` pointed at the file; with `--download-images`, `src` = local path and `title` = original URL (markdownify writes `![alt](src "title")`).
6. **Converter**: markdownify with the options above.
7. **Markdown post-processing**: none in v2, but the pipeline keeps an ordered slot for Markdown → Markdown transformations, empty by default, so adding one later moves no seam (human's request).

**Metadata** is read separately from the **original** DOM, before the pre-pass (§6). The loss detector compares stage 6's input with its output (§8).

Why on the DOM and not the Markdown: "an image in the body" is an `<img>` inside the main content, not a regex over `![…](…)` that breaks on parentheses or images inside links; markdownify would carry multi-MB `data:` URIs through the Markdown; and the Markdown stays exactly what the converter wrote, which is what the detector measures.

### 4. Pre-pass

v2 inherits the seven transformations of `bench/prepass.py` with their tests ([16](16-bench-unit-tests.md)): SVG and empty `role=img` labels; marker classes → ✓/✗; lazy images; unhide `[hidden]` and inline `visibility: hidden`; unwrap `<details>`; drop permalink anchors; NBSP → space. The pre-pass gains `+3` (defuddle) to `+13` (Readability + turndown) body assertions and breaks none ("Pre-pass effect"). Per-transformation attribution was not measured.

One change: the `#anchor` rewriting widens to **absolute URLs**, every `href` and `src` resolved against `<base href>` or the final URL after redirects. markdownify resolves nothing (C26 keeps `/images/features/e.gif` relative), 04 promises `![alt](absolute-src)`, and the `.md` travels alone. The scorer already resolves URLs, so no score moves.

### 5. Main content

`main`, `article` or `[role=main]` (outermost matches), else the body, **and the body when the matches hold less than 10 % of the body's visible text** (`MIN_TEXT_SHARE` in `bench/scope.py`). Measured (probe over the pre-passed snapshots): the matches hold 0.25 or more of the text on 17 of 18 pages with matches, and 0.03 on Percona, where the only matches are six related-post `article` cards. The rule changed Percona only: +2 for C8, C16, C25 and C26, +1 for C27; the threshold sits on a thin sample and stays a constant in the code.

### 6. Metadata: our own reader

For each field the first source that has it wins:

| Field | 1. JSON-LD article node¹ | 2. `<meta>` / `itemprop` | 3. Page, inside the main content |
| --- | --- | --- | --- |
| `author` | `author` name(s), `@id` references resolved, joined with `, ` | `name=author`, `article:author` (not a URL) | `a[rel~=author]` or a link to an `/author/` path |
| `date_published` | `datePublished` | `article:published_time`, `itemprop=datePublished` | first `<time datetime>` |
| `date_modified` | `dateModified` | `article:modified_time`, `og:updated_time`, `itemprop=dateModified` | **never guessed** |

¹ `Article`, `BlogPosting`, `NewsArticle`, `TechArticle`, `ScholarlyArticle`, `Report`.

"Metadata by field": C30 passes **author 5/5, date_published 5/5, date_modified 3/3**, against 4/5, 5/5, 1/3 for C25 (trafilatura + `htmldate.find_date(original_date=False)`). thebuild's `dateModified` was never hard to find: it is in its JSON-LD and in `article:modified_time`, and htmldate returned the published date. Only PlanetScale needs step 3 (`<a href="/blog/author/shlomi">` and `<time dateTime>` inside its `<article>`). No new dependency.

Probe of the 19 static pages where the reader finds any field (5 of them asserted): the byline step fires on PlanetScale only; product pages give the organisation as author through `<meta name="author">` (accepted: it is what they declare); Redgate's Confluence pages carry human-readable dates in `itemprop` `content`. Hence:

- **Dates are normalised to ISO 8601**: date-time with offset when the source has one, else `YYYY-MM-DD`. A value that does not parse does not count, and the next source is tried. Human-readable dates are parsed only in unambiguous forms (month as a word, 4-digit year); never `03/04/2025`. Stdlib only (`datetime.fromisoformat` plus a short `strptime` list), not `dateparser`. Not built into the bench prototype: the scorer only checks the `YYYY-MM-DD` prefix. Recorded for 04 as a comment.
- `title` and `language` follow the same pattern (`headline`/`og:title`/`<title>`, `<html lang>`); the corpus asserts neither.

### 7. Escalation to render (`--render auto`)

"Headless input": `scope-markdownify+pp` goes from 16/21 static to 21/21 rendered on the 6 HAR cases. In `results.json` the whole gain is the two `js-rendered` cases (Devart ordering 0 → 3, pgCompare pricing 2 → 4); the other four score the same either way. An unneeded render costs time, a missed one costs content, so the triggers may fire generously. `auto` escalates on a closed list of generic signals in the static DOM:

1. `aria-busy="true"`, or `role=status`/`role=progressbar`, inside the main content;
2. an empty SPA root (`#app`, `#root`, `#__next`, `#__nuxt` with no text);
3. main content with almost no text (a small constant, for SPA shells).

Probe over the 37 `page.html`: signal 1 fires on pgCompare pricing only (`<span role="status" aria-busy="true">…Loading price</span>`, 4 times); signal 2 on the two Devart docs pages, which pass statically (a wasted render, no harm). A `<noscript>` mentioning JavaScript was rejected: it fires on Enterprise Craftsmanship and pyrseas.

**Accepted limit: Devart ordering does not escalate.** Its three `div.pricing-wrap` are empty and nothing generic marks them; its body has 2,276 characters of text, more than legitimate static pages (apgdiff links 1,460, Redgate data types 1,091), so a text threshold would be fitted to one case. The agent has `--render always`; `skills/webharvest/SKILL.md` will say to retry pricing or ordering pages that come out empty with it.

### 8. Loss detector: diagnostic only

It compares the converter's input (pre-passed main-content DOM) with its Markdown, and emits `suspected_loss` with the signals in `detail` (`text coverage 0.52; li 123→22`). **No retry**: there is one converter. Markdown that comes out empty from main content with text is a converter failure, reported as `no_content` (04's code).

Two signals, both kept:

- **Text coverage**, the share of the DOM's words (4+ letters) present in the Markdown. Probe: C26 ≥ 0.86 on every page except pgCompare pricing (0.77) and the xsql iframe page (0, a discovery case); xberg 0.00 on ApexSQL (the `<form>`) and 0.52 on Altova, a real loss that no assertion covered; trafilatura 0.38–0.59 on its big losses.
- **Structural counts** (`h1`–`h6`, `li`, `img`, `tr`, `pre`, excluding what a Markdown table cannot hold) against their Markdown syntax: a count of 3 or more that loses over half. They catch small structured losses that coverage misses (trafilatura on pgdiff trailing: headings 20 → 0 at coverage 0.95; pg_dump: 15 → 0 at 0.99). They depend on the converter's syntax; on C26 they still flag pgCompare pricing (headings 10 → 2) and ApexSQL KB (images 12 → 1) with no failed assertion.

**Calibration belongs to the implementation slice**, with thresholds as constants and this acceptance criterion: no `suspected_loss` on corpus pages without real loss, and a hit on a reduced fixture of each loss seen (xberg `<form>`, trailing section, dropped lists). The two C26 false positives are resolved there, or the count causing them is dropped. Once webharvest is a bench subject, the corpus can assert `diagnostics: [suspected_loss]`.

### 9. What stays unsolved statically

C26 fails 10 body assertions:

| Assertions | Case | Decision |
| --- | --- | --- |
| 5 | Devart ordering (3), pgCompare pricing (2) | render: pricing escalates (§7); Devart ordering is the accepted miss |
| 2 | Idera 404, Idera turnstile | the 04 gate |
| 1 | Percona Crayon `code_blocks` | **known v2 limit**, no local workaround (human's decision) |
| 1 | pgCompare product `not_contains` | **accepted noise** |
| 1 | apgdiff links `not_contains` | **accepted noise** |

- **Crayon** (`urvanov-syntax-highlighter`): the plugin writes each block twice, a line-number table and a hidden `textarea` with the plain code, so markdownify outputs the code as loose paragraphs plus a `| 1 2 3 … |` table. Content present, not fenced, duplicated. The human's upstream fix, [adbar/trafilatura#1221](https://github.com/adbar/trafilatura/pull/1221) for [#1187](https://github.com/adbar/trafilatura/issues/1187) (class-agnostic: a one-row, two-cell table whose first cell holds consecutive line numbers matching the code's lines becomes code), is open, with the maintainer's requested change pushed (`277602e`), verified on GitHub on 2026-12-13. It will improve the bench's trafilatura rows, not v2's output. If the limit bites in real use, the candidate workaround is to port that rule into the pre-pass.
- **Noise**: pgCompare's text sits in `section.use-case-tiles` article cards inside `<main>`; apgdiff's donation text in the `span.LeftPane` sidebar of a page without `<main>`. Removing them needs boilerplate heuristics, which is what cost recall in trafilatura, Readability and defuddle. **Faithfulness (recall) comes before cleanliness.**

### 10. Knobs

**No new flag or environment variable.** v2 ships with 04's surface (`--render`, `WEBHARVEST_RENDER`, `WEBHARVEST_CHROME`). The escalation signals, `MIN_TEXT_SHARE`, the detector thresholds, the converter and its options, and the pre-pass are not tunable: they are constants calibrated with the bench, and the agent overrides escalation with `--render always|never`. `--scope SELECTOR` (forcing the main-content element) is the one candidate, moved to the map's fog: on the corpus, the remaining boundary errors are not fixed by a selector.

### 11. Requirement: the bench measures webharvest's own stages

The human expects to re-measure with new library versions and more pages. v2 builds its pipeline from stages with explicit configuration (pre-pass, main content with its threshold, converter with its options, metadata reader), and the bench imports them instead of copying them, as ticket 16 already says for the pre-pass. Upgrading markdownify or adding pages is then `bench run` plus comparing rows, and webharvest itself becomes a bench subject (as [05](05-run-benchmark.md) planned), which makes the `diagnostic*` and `discovery` keys scorable.

### Inputs left in other tickets

- [04](04-output-contract.md), comment: what goes in `extractor`, the `rendered` and `suspected_loss` details, ISO 8601 dates, and `no_content` for empty Markdown.
- [07](07-upstream-triage.md), comment: new upstream candidates, and #1187/#1221 already filed.
- [12](12-package-seams.md), comment: the stages and their order, the Markdown post-processing slot, the detector's place, and the bench requirement.

## Comments

**2026-12-16, from [Design the package seams](12-package-seams.md).** §8 refined with the human's approval: the loss detector compares the converter's input with the **final** Markdown, after the post-processing slot of §3 step 7, not with the converter's raw output. With post-processing empty in v2, nothing measured here changes. The detector also emits `no_content`. Seams in [ADR 0001](../../../docs/adr/0001-package-seams.md).

**2026-12-17, from [ticket 28](28-loss-detector.md).** §2's `keep_inline_images_in=["td", "th"]` was replaced, with the human's approval: `Markdownify` writes every image as `![alt](src "title")`, in a heading or anywhere in a table cell, because markdownify wrote an image that is not a cell's own child as its alt alone (ApexSQL KB, pgCompare pricing), against 04's "every image stays in place". No assertion moved; only those two outputs of C26 and C30. §8's counts also leave out what Markdown cannot hold in a link or a code block, besides a table cell, and its numbers were re-measured on the in-DOM pipeline (28's Answer).

**2026-12-20, from [ticket 29](29-render-escalation.md), approved by the human.** §7's signal 1 is narrowed. It fired on Postgres.ai's blog (postgresai-lock-timeout) for a reading-progress bar (`role=progressbar aria-valuenow="0"`) and an empty `role=status` live region, which load nothing; §7's probe had not reported it. It now fires, inside the main content, on `aria-busy="true"`, on a progress bar without `aria-valuenow` (WAI-ARIA 1.2, `#progressbar`: the author omits it when the value is indeterminate, read 2026-12-20) and on a status with visible text. Re-probed on the 37 static snapshots: signal 1 fires on pgCompare pricing only, as §7 says; live, Postgres.ai is no longer rendered and pgCompare still is.
