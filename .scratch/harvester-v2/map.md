# Map: webharvest v2

Label: `wayfinder:map`

## Destination

`webharvest` implemented in its own repo (`~/development/try/llm-wiki/webharvest`) as a src-layout Python package + CLI that turns URLs / doc trees into **faithful Markdown with explicit diagnostics** (HTTP/DNS errors, WAF/challenge blocks, JS-rendered content, detected extraction loss), with its extraction strategy chosen by a **reproducible benchmark**. Consumers migrated (`database-diff-tools` and the global `deep-research` skill drop their `harvest_web.py` copies), and upstream-worthy extractor failures drafted as issues/PRs and published with per-item human approval.

## Notes

- **Execution is in scope** (overrides wayfinder's "plan, don't do"): the map ends with v2 implemented and consumers migrated.
- Origin of the pain: `database-diff-tools/meta/friction-log.md` (~10 harvesting entries, 2026-11-21 → 2026-12-09). Today's `harvest_web.py` only falls back to `markitdown` when `trafilatura` returns _empty_ output, so **partial silent loss** (lists, SVG/CSS/img checkmark tables, trailing sections, JSON-LD `dateModified`, inline images) is never caught, and `curl -f` masks HTTP 403/404/DNS as `[SKIP] No extractable content`.
- Repo content in **English**. Follow the user's CLI conventions (see ticket 01).
- **Corpus is hybrid**: (1) committed manifest of real problematic URLs + must-contain / must-not-contain assertions; (2) full HTML snapshots in a gitignored snapshot dir (not plain `.cache/`, which `clean.sh --all` wipes) with capture date (+ Wayback URL when available); (3) committed **minimal hand-reduced HTML fixtures** per failure pattern — offline regression tests _and_ upstream reproductions. Never commit full third-party pages.
- **Extractor families**: local HTML→MD (any language, called via subprocess) by default; headless browser (local Chrome) as automatic escalation for JS-rendered content; **remote services (Jina Reader, Firecrawl…) only as a benchmark ceiling, never in the CLI**.
- **DOM pre-pass is part of v2** (from the extractor landscape): icons/SVG/aria-labels → text, unwrap `<details>`, unhide `[hidden]` tab panels, strip permalink anchors, normalise `\xa0`, before any extractor runs. Main-content boundary detection and HTML→Markdown conversion are treated as separate, swappable stages.
- Orchestrator stays in Python; non-Python extractors are invoked as binaries if the benchmark justifies them.
- **Images**: always keep `![alt](absolute-src)` placeholders in place; optional `--download-images`; flag likely image-borne evidence in diagnostics. No OCR/vision.
- **Discovery**: generic mechanisms (sitemap.xml / robots.txt sitemaps, `<iframe>`/`<frame src>`, links from rendered DOM after headless escalation). Platform adapters (Confluence REST/CQL first) **only** if a benchmark discovery case still fails generically.
- **Access**: normal browser User-Agent; precise diagnostics for 403/429/challenge/WAF/DNS; **no challenge/captcha evasion**; respect `robots.txt` + per-host rate limit; Wayback Machine as explicit opt-in fallback with polite throttling.
- **Upstream**: triage into clear bug / broadly useful improvement / niche (don't PR niche). Draft locally; publishing each issue/PR is a HITL task needing explicit per-item approval. Local workarounds never depend on upstream merges.
- Skills to consult: `/grilling`, `/domain-modeling` for grilling tickets; `/research` or `/deep-research` for research; `/tdd` for implementation slices; `/codebase-design` for package seams.

## Decisions so far

<!-- one line per resolved ticket: [title](issues/NN-slug.md) — gist -->

- [CLI conventions from the user's existing CLIs](issues/01-cli-conventions.md) — follow the redmine-cli/sigd-controlplane lineage (src-layout, uv_build, pytest tiers, ruff ALL, prek, scripts/*.sh, thin CLI + Protocols); 20 divergences split into the output-contract and scaffolding grilling tickets.
- [Landscape of HTML→Markdown extractors to benchmark](issues/02-extractor-landscape.md) — 10-config shortlist (trafilatura 2.4.0 baseline, defuddle, Readability+turndown, readability-lxml→xberg, selector→htmd, mdream, markitdown, headless dump-dom; Jina/Firecrawl ceilings); no extractor handles text-less checkmarks → v2 needs its own DOM pre-pass; boundary detection and conversion are separate choices; docling and crawl4ai excluded from the CLI.
- [Relevance of Simon Willison's tooling](issues/09-simonw-tooling-relevance.md) — none adopted as a component; borrowed: HAR record/replay for JS-rendered corpus cases, own headless error→diagnostic mapping, showboat-style regenerable results doc + `bench verify`; pre-pass must unhide `[hidden]` panels.
- [Build the benchmark corpus](issues/03-build-corpus.md) — 39 cases in `corpus/manifest.yaml` (29 reproducible, 6 changed, 2 not reproducible, 3 controls; format and matching rules in `corpus/README.md`), with snapshots, HARs and Wayback URLs in the gitignored `corpus/snapshots/` via `corpus/capture.py`. Corrections: pgmig's "Zensical skips" were masked 404s from resolving links against the pre-redirect URL; AWS WAF now answers 202 challenges; 404 bodies are extractable pages. Strict-CSP case: PlanetScale.
- [Package scaffolding decisions](issues/08-scaffolding-decisions.md) — 16-point list for the scaffold: argparse, flat layout (module list provisional), Python >=3.14, `bench/`+`corpus/` outside the wheel with a `bench` dep group, no config file (`WEBHARVEST_*` env), manual SemVer, tiers + opt-in `network`, coverage 90 ratchet, redmine-cli toolchain + blocking `ty` with fresh versions, `AGENTS.md` only, shipped `skills/webharvest/SKILL.md` symlinked by `install.sh`, Conventional Commits, httpx behind `Fetcher`, `--log-level`; public personal repo, license pending.
- [Scaffold the package](issues/11-scaffold-package.md) — green skeleton on a fresh clone: redmine-cli tooling with fresh versions under the 7-day cooldown, `cli.py`/`config.py`/`exit_code.py` test-first (100 % coverage), ty over `src`/`bench`/`corpus`, `CPY` ignored until the license, `bench` in uv's default groups, `clean.sh --all` verified to keep `corpus/snapshots/`; `.scratch/` and generated `bench/` results are not formatted or linted. Fixed on the way: `capture.py` ignored the manifest's `incident.date` for Wayback lookups; corpus recaptured on 2026-12-11.
- [Run the extractor benchmark](issues/05-run-benchmark.md) — `bench/` (`python -m bench run|report|verify`, results in `bench/RESULTS.md`): 22 offline configs + Jina live ceiling. Today's harvest_web 38 % of body assertions; selector scope → htmd or markitdown after a DOM pre-pass 88 %, above defuddle (71 %→74 %), trafilatura 2.4.0 (56 %) and Jina (76/125). Pre-pass helps every extractor, breaks nothing. Rendered DOM needed only for the two JS-rendered cases. Unsolved statically: thebuild `dateModified` (htmldate misses it), Percona Crayon code; byline author only via defuddle.
- [Should `bench/` have unit tests?](issues/16-bench-unit-tests.md) — tests for what measures or what v2 inherits: scorer (pass + fail test per `corpus/README.md` rule, regression per bug) and pre-pass (positive + negative per transformation; tests move with it at the port, then `bench/prepass.py` is deleted); plumbing gets a test only when `verify` can't catch the bug and no subprocess mock is needed, else a probe in the Answer; normal tiers, no marker, outside coverage. Rule owned by `docs/contributors/testing.md`.
- [Fix the bench scorer](issues/13-fix-bench-scorer.md) — all 10 review findings reproduced and fixed, rules documented in `corpus/README.md` (extra marker sets kept, `images` position dropped, code language = first info-string word, absent metadata field = `n/a`); scorer split into `bench/markdown.py`, `bench/rows.py`, `bench/scoring.py`. No body score changes on today's outputs; 46 offline + 8 Jina metadata assertions go `fail`→`n/a` (input for ticket 15).

## Not yet specified

- **Implementation slices** — (skeleton done in [Scaffold the package](issues/11-scaffold-package.md); module seams are [Design the package seams](issues/12-package-seams.md)) fetch layer with precise HTTP/DNS/WAF diagnostics; discovery (sitemap/iframe/rendered DOM; resolve relative links against the post-redirect URL); headless escalation trigger; extraction-loss detector (raw-HTML structural counts vs. Markdown?); metadata (JSON-LD author/datePublished/dateModified); image placeholders; Wayback opt-in. Sharpen once output contract (04) and extraction strategy (06) are decided.
- **Readability.js injection under strict CSP** — if a JS-side boundary extractor runs inside the headless page, how to inject a pinned local copy on strict-CSP pages; test on the `planetscale-schemadiff-blog` corpus case (CSP `script-src 'self' 'nonce-…'`, HAR recorded). HAR replay with Playwright `route_from_har` lives here, not in the bench (ticket 05 scores the saved `rendered.html`).
- **Headless runtime choice** — Playwright for Python vs. Node, or Chrome `--dump-dom` directly; depends on benchmark (05) results for the headless family.
- **Upstream drafts & publication** — one draft + one HITL publish task per item surviving triage (07).
- **Consumer migration** — `database-diff-tools`: delete `scripts/harvest_web.py`, update `AGENTS.md` structure/ownership, `wiki-ingest` `references/tool.md` & `references/article.md`, close harvesting entries in `meta/friction-log.md` (`harness:` plane commit). `~/.claude/skills/deep-research`: delete `scripts/harvest_web.py` copy, rewrite `SKILL.md` harvesting section.
- **Distribution** — repo is public on the human's personal GitHub, versioning is manual SemVer + tags (see [Package scaffolding decisions](issues/08-scaffolding-decisions.md)). Still open: when to create the remote and push (HITL); install channel for consumers (`uv tool install --editable .` locally vs. `git+https`); channels for the shipped skill beyond the `install.sh` symlink (`npx skills add`, Claude Code plugin marketplace, wheel + `webharvest skill path`).

## Out of scope

- src-layout refactor of `database-diff-tools`' own scripts (`build_wiki.py`, `fetch_repo_meta.py`, …) — separate future effort; parked in that repo's `meta/inbox.md`.
- PDF harvesting — PDFs are reported as "PDF, not processed" in diagnostics, nothing more (for now).
- OCR / vision on images — the consuming agent is multimodal and reads images directly.
- Remote extraction services in the CLI — benchmark ceiling only.
- Challenge/captcha evasion (solvers, stealth plugins).
- Waiting for upstream merges — the map closes once approved issues/PRs are filed.
