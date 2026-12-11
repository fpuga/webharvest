# Extractor landscape for the webharvest benchmark

Research for [issue 02](../issues/02-extractor-landscape.md). Snapshot date: **2026-12-10**.

Evidence labels used throughout:

- **`gh`**: GitHub API (`gh api repos/...`, `/releases`, `gh search issues`), or the npm, PyPI, crates.io or Hugging Face registry APIs.
- **`code`**: I read the source (installed package or repo file).
- **`docs`**: README or official docs. These are the vendor's own claims, not checked.
- **`smoke`**: I ran the tool locally on the synthetic fixture in the [Appendix](#appendix-smoke-fixture-and-raw-results). This is one hand-made page, not the benchmark. Treat it as a "does the mechanism exist at all" check.
- **`(unverified)`**: I could not confirm it from a primary source.

---

## Summary

1. **Upgrade trafilatura before benchmarking it.** Version 2.4.0 (2026-11-23) is the release the benchmark should use; the local copy is 2.3.1. Its notes list fixes for several of our patterns: Markdown code-block language hints ([#1083](https://github.com/adbar/trafilatura/pull/1083)), permalink anchors (¶/§) leaking into output ([#1019](https://github.com/adbar/trafilatura/issues/1019)), lazy-loaded, `srcset` and `<noscript>` images (#1167/#1174), lists, and JSON-LD author preference. The smoke test confirms that 2.4.0 now emits ` ```python `, drops the `¶` anchors and prefers the JSON-LD author. It still drops every table checkmark that is not a text character (SVG, `<img alt>`, CSS icon, `td.checked`). It still has no `dateModified` field: `Document` has a single `date`, and htmldate runs with `original_date=True` (`code`). It also still leaves `\xa0` inside `<pre>`.
2. **No extractor solves the "image-borne evidence" problems on its own.** On the fixture, all 14 configurations lost the CSS-icon (`<span class="icon--tick">`) and `<td class="checked">` cells, because those cells contain no text to convert. Only xberg-io `html-to-markdown` kept the inline-SVG checkmark: it inlines it as a data-URI image and uses `aria-label` as the alt text. Ten of the 14 configs left `\xa0` inside `<pre>`. **Conclusion:** webharvest needs its own DOM pre-pass before any extractor: icon and SVG to text, `aria-label`/`title` to text, `<details>` expansion, permalink stripping, and NBSP normalisation. The benchmark should score "pre-pass + extractor", not the bare extractor.
3. **Main-content boundary and Markdown conversion are separate decisions.** Most of the strong 2025–2026 converters keep the full page:
   - full-page converters: `htmd` (Rust), `html-to-markdown` (Go, JohannesKaufmann), `html-to-markdown` (xberg-io, Rust core with Python bindings), `mdream` (Rust core, npm CLI), pandoc, markitdown;
   - main-content extractors: `defuddle`, Readability (JS and ports), trafilatura, docling (partially, see below).
   - The best-looking pipelines pair a boundary detector with a converter, or apply a cheap `main`/`article` selector scope.
   - markitdown is **not** a main-content extractor despite the "Print only the main content" comment in its source. It converts the whole `<body>` with markdownify after removing only `<script>`/`<style>` (`code`), so nav and footer are kept.
4. **Defuddle is the strongest single main-content contender on the fixture**, and it is actively maintained: 0.19.13, 2026-11-20, about 10k stars, MIT, with a `defuddle parse --markdown --json` CLI. It kept the lists, the `<img alt>` checkmarks, the code language and the trailing section, and it normalised NBSP. Weaknesses:
   - It drops the H1 and the non-meta byline (the title moves into the metadata).
   - It reports `site: "Ada Lovelace"` (the author's name) on the fixture.
   - It has no `dateModified` field; the raw JSON-LD is exposed in `schemaOrgData`.
   - Its tracker has many open "removed as navigation" bugs ([#565](https://github.com/kepano/defuddle/issues/565), [#428](https://github.com/kepano/defuddle/issues/428), [#547](https://github.com/kepano/defuddle/issues/547)).
   - Its README says: "Beware! Defuddle is very much a work in progress!"
5. **Two metadata pieces can be filled cheaply in Python:**
   - **Modified date:** `htmldate.find_date(html, original_date=False)` returns the modified date (it gave 2026-11-02 on the fixture), while `original_date=True` returns the published date (`code` + `smoke`). htmldate is already a trafilatura dependency.
   - **JSON-LD and OpenGraph:** extruct (BSD-3) can supply full JSON-LD/OpenGraph objects. Its last PyPI release is 0.18.0 (2024-11), but the repo was still pushed to in 2026-10.
6. **Headless rendering:** `google-chrome --headless --dump-dom` works locally (about 1.4 s on a trivial JS page, `smoke`) and can feed any extractor through a file. Playwright adds waits, scrolling, `<details>` expansion and shadow-DOM serialisation. Playwright for Python ships its own Node driver (a 54 MB wheel) and can drive the installed Chrome via `channel="chrome"` without downloading browsers. **crawl4ai depends on `patchright` and `playwright-stealth`**, which conflicts with the map's "no challenge evasion" rule. Treat it as reference only, not a dependency.
7. **Small local models** (ReaderLM-v2 at 1.5B parameters under **CC-BY-NC-4.0**; MinerU-HTML at 0.5–0.75B under Apache-2.0, recommended with vLLM on a GPU) are noted but too heavy for the CLI. MinerU-HTML's self-reported WebMainBench table (Trafilatura 0.64 vs MinerU-HTML 0.90 ROUGE-N F1) is vendor marketing until reproduced.
8. **Remote ceilings:**
   - Jina Reader works keyless at **20 RPM**; a free key gives 10M tokens. The page contradicts itself on the keyed RPM (500 vs 100).
   - Firecrawl's free plan is **1,000 credits a month**, 1 credit per `/scrape`, 10 scrapes per minute and 2 concurrent requests (`docs`).
   - Both are enough for a corpus of about 50 URLs.

---

## Comparison table

Scope: **MC** = main-content extraction (boilerplate removal); **FP** = full-page conversion (keeps nav/footer unless scoped); **MC\*** = semantic layering (docling moves header/footer/nav into "furniture", which the Markdown export leaves out).

| Candidate                                                          | Family / lang                                 | Licence                     | Latest release (date)                                                                               | Last commit            | Stars         | CLI                                                                                  | Scope                                            | Local                                | Notes                                                                                                                |
| ------------------------------------------------------------------ | --------------------------------------------- | --------------------------- | --------------------------------------------------------------------------------------------------- | ---------------------- | ------------- | ------------------------------------------------------------------------------------ | ------------------------------------------------ | ------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| trafilatura                                                        | 1 / Python                                    | Apache-2.0                  | v2.4.0 (2026-11-23)                                                                                 | 2026-12-10             | 7.3k          | yes                                                                                  | MC                                               | 2.3.1 (uv tool)                      | baseline; upgrade to 2.4.0                                                                                           |
| defuddle (kepano)                                                  | 1 / TS (Node CLI)                             | MIT                         | 0.19.13 (2026-11-20)                                                                                | 2026-11-21             | 10.3k         | yes (`defuddle parse`)                                                               | MC                                               | npx                                  | best MC smoke result                                                                                                 |
| @mozilla/readability + turndown (+ `@joplin/turndown-plugin-gfm`)  | 1 / JS                                        | Apache-2.0 / MIT / MIT      | readability npm 0.6.0 (**2025-03-03**); turndown 7.2.5 (2026-11-04); gfm plugin 1.0.71 (2026-11-12) | readability 2026-07-09 | 11.6k / 11.5k | no (≈20-line script)                                                                 | MC → converter                                   | npx                                  | readability has had no release in 21 months; original `turndown-plugin-gfm` last released 2018 (use the Joplin fork) |
| readability-lxml                                                   | 1 / Python                                    | Apache-2.0                  | 0.9 (2026-08-26)                                                                                    | 2026-08-27             | 2.9k          | no (lib)                                                                             | MC (HTML out)                                    | uvx                                  | "updated to match latest readability.js" (`docs`)                                                                    |
| newspaper4k                                                        | 1 / Python                                    | MIT                         | 0.9.6.1 (2026-11-01)                                                                                | 2026-11-01             | 1.2k          | yes                                                                                  | MC, **plain text only**                          | uvx                                  | news-oriented; lost image alt and trailing list in smoke                                                             |
| markitdown                                                         | 1 / Python                                    | MIT                         | v0.1.10 (2026-12-03)                                                                                | 2026-12-03             | 201k          | yes                                                                                  | **FP** (whole `<body>`)                          | 0.1.9 (uv tool)                      | markdownify-based; current fallback                                                                                  |
| docling                                                            | 1 / Python                                    | MIT                         | v2.158.0 (2026-12-10)                                                                               | 2026-12-10             | 72k           | yes                                                                                  | MC\*                                             | 2.144.0 (uv tool)                    | **5.9 GB** venv, about 7 s per page cold; drops image src                                                            |
| pandoc                                                             | 1 / Haskell                                   | GPL-2.0+                    | 3.14 (2026-11-12)                                                                                   | 2026-12-10             | 47k           | yes                                                                                  | FP                                               | **3.1.3 (apt, old)**                 | Lua filters possible; `gfm` emits raw HTML for complex tables unless `-raw_html`                                     |
| html2text (Alir3z4, Python)                                        | 1 / Python                                    | **GPL-3.0**                 | 2025.4.15 (2025-04-15)                                                                              | 2025-10-28             | 2.2k          | `python3 -m html2text`                                                               | FP                                               | Debian `python3-html2text` 2024.2.26 | **`/usr/bin/html2text` is a different tool** (C++ 1.3.2a, plain text)                                                |
| markdownify                                                        | 1 / Python                                    | MIT                         | 1.2.4 (2026-11-18)                                                                                  | 2026-11-18             | 2.3k          | no                                                                                   | FP                                               | (inside markitdown)                  | converter only                                                                                                       |
| html-to-markdown (xberg-io, formerly Goldziher / kreuzberg)        | 1 / Rust core; Python, Node and Rust bindings | MIT                         | v4.0.1 (2026-12-09)                                                                                 | 2026-12-10             | 0.9k          | Rust `html-to-markdown-cli` (**needs rustc ≥ 1.99**, local is 1.92); Python lib only | FP (+ preprocessing presets)                     | uvx (lib)                            | only tool to keep SVG `aria-label`; emits meta `modified_time` in frontmatter                                        |
| htmd (letmutex)                                                    | 1 / Rust                                      | Apache-2.0                  | v0.7.0 (2026-11-29)                                                                                 | 2026-12-04             | 465           | `htmd-cli` 0.5.6 (crate)                                                             | FP                                               | built in scratchpad                  | about 4 ms per call; leaks `<title>` and JSON-LD `<script>` text unless `--ignored-tags` is set                      |
| html-to-markdown (JohannesKaufmann, Go)                            | 1 / Go                                        | MIT                         | v2.5.2 (2026-06-07)                                                                                 | 2026-08-03             | 3.9k          | `html2markdown` (prebuilt binaries, .deb)                                            | FP + `--include-selector` / `--exclude-selector` | release binary in scratchpad         | table plugin; `--domain` absolutises links                                                                           |
| mdream (harlan-zw)                                                 | 1 / Rust core (napi) + JS                     | MIT                         | v2.2.1 (2026-11-25)                                                                                 | 2026-12-10             | 1.0k          | `mdream` (npm)                                                                       | FP; `--preset minimal` ≈ MC                      | npx                                  | absolutises links with `--origin`; claims to power Cloudflare's `/markdown` endpoint (`docs`, unverified)            |
| node-html-markdown                                                 | 1 / TS                                        | MIT                         | 2.0.0 (2025-11-14)                                                                                  | 2025-11-14             | 271           | no                                                                                   | FP                                               | npx                                  | fast; unremarkable                                                                                                   |
| dom_smoothie                                                       | 1 / Rust                                      | MIT                         | 0.20.0 (2026-11-21)                                                                                 | 2026-11-21             | 240           | no (lib)                                                                             | MC (+ `TextMode::Markdown`)                      | —                                    | Readability port                                                                                                     |
| readabilityrs                                                      | 1 / Rust                                      | Apache-2.0                  | v0.1.5 (2026-12-04)                                                                                 | 2026-12-04             | 96            | no (lib)                                                                             | MC (+ Markdown)                                  | —                                    | claims 119/130 Mozilla tests (`docs`)                                                                                |
| spider_transformations / `fast_html2md` / `llm_readability`        | 1 / Rust                                      | MIT                         | 2.39.13 (2026-04-30) / 0.0.66 / 0.0.17                                                              | 2026-10-08             | 2 / 79 / 17   | via `spider_cli`                                                                     | MC / FP                                          | —                                    | tied to the spider crawler; very few users of the transformation crate                                               |
| go-readability                                                     | 1 / Go                                        | MIT                         | —                                                                                                   | 2025-12                | 939           | —                                                                                    | MC                                               | —                                    | **archived**; successor is `codeberg.org/readeck/go-readability/v2` (20 stars)                                       |
| go-trafilatura                                                     | 1 / Go                                        | Apache-2.0                  | v2.2.6 (2026-09-29)                                                                                 | 2026-09-30             | 157           | yes                                                                                  | MC                                               | —                                    | port of trafilatura **2.2.0**, so it inherits the same failure modes                                                 |
| ReadabiliPy                                                        | 1 / Python (+ Node)                           | MIT                         | v0.3.0 (2024-12-02)                                                                                 | 2024-12                | 360           | yes (unverified)                                                                     | MC                                               | —                                    | stale                                                                                                                |
| @postlight/parser                                                  | 1 / JS                                        | Apache-2.0 (npm: MIT)       | 2.2.3 (2022-10)                                                                                     | 2024-07                | 5.8k          | yes                                                                                  | MC                                               | —                                    | **unmaintained**                                                                                                     |
| magic-html / resiliparse / inscriptis / jusText / goose3 / dragnet | 1 / Python                                    | various                     | 2025–2026                                                                                           | —                      | <1.3k         | partial                                                                              | MC or text                                       | —                                    | text-oriented or research tools; low value for Markdown fidelity                                                     |
| ReaderLM-v2 (Jina)                                                 | 1 / local model                               | **CC-BY-NC-4.0**            | HF 2025-03-04                                                                                       | —                      | —             | —                                                                                    | MC → MD                                          | —                                    | 1.54B parameters; non-commercial licence                                                                             |
| MinerU-HTML (opendatalab)                                          | 1 / local model                               | Apache-2.0                  | v1.1.3 (2026-11-06)                                                                                 | 2026-11-06             | 305           | lib                                                                                  | MC (HTML out)                                    | —                                    | 0.5–0.75B; vLLM/GPU recommended; falls back to trafilatura                                                           |
| Chrome `--headless --dump-dom`                                     | 2                                             | proprietary binary          | Chrome 158 local                                                                                    | —                      | —             | yes                                                                                  | DOM only                                         | yes                                  | about 1.4 s; `--virtual-time-budget`                                                                                 |
| Playwright (Python / Node)                                         | 2                                             | Apache-2.0                  | py v1.65.3 (2026-12-01) / node v1.66.0 (2026-12-10)                                                 | 2026-12-10             | 15k / 102k    | yes                                                                                  | DOM only                                         | —                                    | `channel="chrome"` reuses local Chrome                                                                               |
| crawl4ai                                                           | 2 (bundled)                                   | Apache-2.0                  | v0.9.6 (2026-11-20)                                                                                 | 2026-11-30             | 89k           | yes                                                                                  | FP + "fit_markdown" filters                      | —                                    | vendored html2text fork; **depends on patchright + playwright-stealth**                                              |
| Jina Reader (r.jina.ai)                                            | 3                                             | service (repo Apache-2.0)   | —                                                                                                   | 2026-12-09             | 12k           | HTTP                                                                                 | MC                                               | —                                    | keyless 20 RPM                                                                                                       |
| Firecrawl                                                          | 3                                             | service (repo **AGPL-3.0**) | v2.11.0 (2026-06-19)                                                                                | 2026-12-10             | 219k          | HTTP / SDK                                                                           | MC (`onlyMainContent`)                           | —                                    | free plan 1,000 credits a month                                                                                      |

Stars, release and commit dates, licences: `gh` / registry APIs, 2026-12-10.

---

## Per-candidate notes

### Family 1: local libraries and CLIs

#### trafilatura (baseline)

- **Repo:** <https://github.com/adbar/trafilatura>. Apache-2.0. v2.4.0 released 2026-11-23; very active, last commit on the snapshot day (`gh`).
- **CLI used:** `trafilatura --markdown --with-metadata --links --images --formatting < page.html`. Flags `--precision` and `--recall` exist (`code`: local `--help`).
- **2.4.0 changes relevant to us** (release notes, `gh`):
  - **Fallback:** a built-in fallback derived from jusText (keeps links, formatting and images), and a revised fallback cascade.
  - **Markdown output:** code-language hints.
  - **Images:** lazy-loaded images, `srcset`, `<picture>` and `<noscript>`.
  - **Text:** fixes to lists, permalink anchors, dialogs, templates and infinite scroll.
  - **Metadata:** a quality gate.
  - **Breaking:** "With tables turned off, all tables are now removed."
- **Smoke test:**
  - Both 2.3.1 and 2.4.0 kept nested lists, `<details>` content and the trailing changelog on this simple page. The list-dropping we see in practice is context-dependent (link density, wrappers), so the benchmark must use real pages.
  - Both versions emptied all four non-text checkmark cells, kept `\xa0` in `<pre>`, and dropped `article:modified_time` and the JSON-LD `dateModified`.
  - 2.4.0 added the `python` language hint, removed the `¶`/`#` permalink anchors, and switched the author from the byline (Grace Hopper) to the JSON-LD author (Ada Lovelace).
- **Metadata model** (`code`): `trafilatura.settings.Document` has a single `date` slot, filled by htmldate with `original_date=True`. A `dateModified` field does not exist. Workaround: call `htmldate.find_date(html, original_date=False)`.
- **Upstream issues:** see [Relevant upstream issues](#relevant-upstream-issues-already-filed).

#### defuddle (kepano)

- **Repo:** <https://github.com/kepano/defuddle>. MIT. npm 0.19.13 (2026-11-20). Very active, 163 open issues. Built for Obsidian Web Clipper.
- **CLI:** `npx defuddle parse <file|url|-> [--markdown] [--json] [--frontmatter] [-l lang] [-u UA]`. Library: `defuddle/node` accepts any DOM (JSDOM, linkedom, happy-dom) (`docs` + local `--help`).
- **Claims** (`docs`): "more forgiving [than Readability], removes fewer uncertain elements"; "consistent output for footnotes, math, code blocks"; "uses a page's mobile styles"; "extracts … schema.org data".
- **Smoke test** (the only main-content extractor that scored well on every text-bearing marker):
  - Kept: nested lists, `<img alt>` as `![Yes](…)`, ` ```python `, the inline diagram, the trailing section, the in-page `#features` link.
  - Normalised NBSP.
  - Dropped the CSS-hidden block (arguably correct).
  - Lost: the H1 and the "By Grace Hopper" byline paragraph (the author came from JSON-LD).
  - `site` was wrongly set to the author's name.
  - There is no `modified` field; the raw JSON-LD is available in `--json` → `schemaOrgData`.
- **Weight:** 2 runtime dependencies; whole `node_modules` with jsdom about 49 MB; about 0.45 s per call including Node startup.

#### Readability family

- **@mozilla/readability:** <https://github.com/mozilla/readability>. Apache-2.0. npm 0.6.0, published **2025-03-03**; the repo was last pushed 2026-07-09 but nothing has been released since. 328 open issues.
  - No CLI. Wrap it with jsdom + turndown (`turndown` 7.2.5, MIT; GFM tables need the maintained fork `@joplin/turndown-plugin-gfm`).
  - **Metadata** (`code`): `publishedTime` comes from JSON-LD `datePublished` and meta tags; there is no modified date.
  - **Smoke test:** kept everything textual, including `<img alt>`. No code language (turndown's fenced-code rule needs a custom rule to read `class="language-*"`). `\xa0` kept.
- **readability-lxml** (<https://github.com/buriy/python-readability>, Apache-2.0, 0.9, 2026-08-26): an in-process Python boundary detector that returns an HTML fragment. With markdownify it behaved like the JS pipeline in the smoke test (no code language).
- **Rust ports:** `dom_smoothie` (0.20.0; Markdown text mode) and `readabilityrs` (0.1.5; claims to pass 119/130 Mozilla test cases (`docs`); Markdown output with "standardization" of Prism/Shiki/rehype code). Both are libraries only, so they would need a small wrapper binary. Worth considering only if Readability-style boundaries win the benchmark and Node is unwanted.
- **Go:** `go-shiori/go-readability` is **archived**; its README points to `codeberg.org/readeck/go-readability/v2` (`gh`, Codeberg API: 20 stars, updated 2026-09-30).

#### markitdown (Microsoft)

- **Repo:** <https://github.com/microsoft/markitdown>. MIT. v0.1.10 (2026-12-03); 0.1.9 is local.
- **HTML path** (`code`: `_html_converter.py`): removes `script` and `style`, then runs `_CustomMarkdownify` over the **whole `<body>`**. It is a full-page converter.
- **Smoke test:** kept everything, including nav and footer text and CSS-hidden text; `<img alt>` checkmarks kept as images; no code language; `\xa0` kept.
- **Weight:** venv about 340 MB, about 1.4 s cold.
- **Open issues:** HTML table bugs ([#2536](https://github.com/microsoft/markitdown/issues/2536) header row lost after `<caption>`/`<colgroup>`; [#2438](https://github.com/microsoft/markitdown/issues/2438) pipes in cells).

#### docling

- **Repo:** <https://github.com/docling-project/docling>. MIT. Very active (v2.158.0, 2026-12-10).
- **HTML backend** (`code`: `backend/html_backend.py`):
  - Walks a semantic tag set and routes `footer`/`header`/`nav` into furniture, which the default Markdown export leaves out. Hence MC\*.
  - Handles `details`.
  - Detects code language internally (`detect_code_language`), but the Markdown export in 2.144 does not output it.
- **Smoke test:**
  - Kept lists, the table `<img alt>` as text ("Yes"), the trailing section and NBSP normalisation.
  - **Dropped image URLs:** inline images become the alt text plus an `<!-- Image not available -->` comment. That breaks the map's `![alt](absolute-src)` requirement.
- **Weight:** venv **5.9 GB**, about 7.3 s per call cold.
- **Verdict:** keep it out of the CLI. It is a cheap optional benchmark row only because it is already installed.

#### pandoc

- **Repo:** <https://github.com/jgm/pandoc>. GPL-2.0-or-later. Upstream 3.14 (2026-11-12); **local apt 3.1.3 is old**.
- **Behaviour:** full-page conversion. `-t gfm` keeps raw HTML for tables it cannot express; use `-t gfm-raw_html` for pure Markdown. Lua filters could implement the icon→text pre-pass, but a Python pre-pass is simpler.
- **Smoke test:** kept everything including nav, `<img alt>` in cells, no code language, `\xa0` kept.

#### html2text (Python) — local-name trap

- `/usr/bin/html2text` on this machine is the **Debian C++ html2text 1.3.2a**, which outputs plain text, not Markdown (`code`: `dpkg -S`, `-help`).
- The Python Markdown converter is installed only as the Debian module `python3-html2text` 2024.2.26, used as `python3 -m html2text`.
- Upstream (<https://github.com/Alir3z4/html2text>) is **GPL-3.0**: last release 2025-04-15, last push 2025-10-28, 135 open issues. Maintenance is slowing.
- crawl4ai vendors a fork of it.

#### xberg-io/html-to-markdown (formerly Goldziher/html-to-markdown, kreuzberg)

- **Repo:** <https://github.com/xberg-io/html-to-markdown>. MIT. v4.0.1 (2026-12-09). Very active, with frequent major bumps (v3 → v4 in 2026-12).
- **Packaging:** Rust core; PyPI `html-to-markdown` (Python ≥ 3.11) is a library only, with no console script (`smoke`: uvx reported "does not provide any executables"). The Rust CLI crate `html-to-markdown-cli` 4.0.1 needs rustc ≥ 1.99, so it did not build with the local 1.92.
- **API** (`code`: the module listing): `convert`, `convert_with_accessible_names`, `PreprocessingOptions` / `PreprocessingPreset`, `HtmlMetadata`, `HiddenContent`, `TableGrid`.
- **Smoke test:**
  - Frontmatter included `meta-article:modified_time` and `published_time`.
  - **Kept the inline-SVG checkmark** (as a base64 SVG data URI with `aria-label` as alt). That is noisy, but no other tool preserved it.
  - `language-python` kept; nav removed, footer kept; `<details>` summary rendered bold; `\xa0` kept.
- **Fit:** the most interesting in-process Python option for "boundary from X + conversion here".
- **Caveat:** API churn (4.0.0 → 4.0.2 within 3 days).

#### htmd (letmutex)

- **Repo:** <https://github.com/letmutex/htmd>. Apache-2.0. v0.7.0 (2026-11-29). 10.9M recent crates.io downloads, so heavily used as a library. Described as "turndown.js-inspired".
- **CLI:** crate `htmd-cli` 0.5.6 (pins htmd 0.5.6), with flags `--ignored-tags` and `--options-file` (`smoke`: built with `cargo install --root <scratch>`).
- **Smoke test:**
  - Full page, about 4 ms per call. Kept everything and the code language.
  - **Emitted the `<title>` text and the raw JSON-LD `<script>` body by default**, so run it with `--ignored-tags head,script,style,noscript`.
  - `\xa0` kept.

#### JohannesKaufmann/html-to-markdown (Go)

- **Repo:** <https://github.com/JohannesKaufmann/html-to-markdown>. MIT. v2.5.2 (2026-06-07). Prebuilt Linux binaries and `.deb` packages; checksum verified.
- **CLI:** `html2markdown --input f.html --plugin-table --domain URL --include-selector main --exclude-selector …` (`smoke` `--help`).
- **Smoke test:** full page; kept everything and the code language; `<img alt>` kept; `\xa0` kept.
- **Open issues:** [#204](https://github.com/JohannesKaufmann/html-to-markdown/issues/204) (`<br>` in a cell trips the table plugin), [#185](https://github.com/JohannesKaufmann/html-to-markdown/issues/185) (code in tables), [#224](https://github.com/JohannesKaufmann/html-to-markdown/issues/224) (code lines merged into one).
- **Selector flags:** `--include-selector` gives a zero-heuristic boundary (`main, article, [role=main]`).

#### mdream (harlan-zw)

- **Repo:** <https://github.com/harlan-zw/mdream>. MIT. v2.2.1 (2026-11-25). In v2 the npm package is a napi wrapper around a Rust core, with prebuilt optional dependencies per platform (`code`: `package.json`).
- **CLI:** `mdream [--origin URL] [--preset minimal] [--format markdown|text|html]` on stdin.
- **Claims** (`docs`, unverified): "Powering Cloudflare Browser Run's /markdown and /crawl"; "Up to 92% fewer tokens".
- **Smoke test** (about 80 ms per call):
  - Default: full page with absolutised links; code language kept; `\xa0` kept.
  - `--preset minimal`: dropped nav, footer and CSS-hidden content while keeping all article markers, so it acts as a light main-content mode.
- A newer contender worth one benchmark row.

#### Other converters and extractors

- **node-html-markdown** (2.0.0, 2025-11; licence `null` on GitHub, MIT on npm): full page, nothing distinctive.
- **newspaper4k**: plain text only, and it lost the trailing list and the image alt in the smoke test. Not suitable.
- **ReadabiliPy** (2024) and **@postlight/parser** (2022 release): stale.
- **go-trafilatura**: a port of the trafilatura 2.2.0 algorithm, so it inherits the same failure modes.
- **magic-html, resiliparse, inscriptis, jusText, goose3, dragnet**: text-oriented or research tools with no fidelity advantage for Markdown.
- **spider-rs transformations** (`spider_transformations`, `fast_html2md`, `llm_readability`): coupled to the spider crawler, with low independent adoption.

#### Local models (noted, not shortlisted)

- **ReaderLM-v2** (`jinaai/ReaderLM-v2`): 1.54B parameters, **CC-BY-NC-4.0** (HF API). The non-commercial licence plus a GPU-class footprint rule it out for the CLI. It is reachable through Jina Reader `X-Respond-With: readerlm-v2` if a ceiling row is wanted.
- **MinerU-HTML** (<https://github.com/opendatalab/MinerU-HTML>, Apache-2.0, models of 0.54–0.75B parameters based on Qwen3-0.6B / Hunyuan-0.5B, 2026):
  - Returns clean HTML, not Markdown, so it still needs a converter.
  - Recommends vLLM on a GPU, and falls back to trafilatura on failure.
  - Self-reported WebMainBench ROUGE-N F1: MinerU-HTML 0.90, Readability 0.65, Trafilatura 0.64, html2text 0.60. This comes from a vendor benchmark (`docs`), so treat it as a claim.

### Family 2: headless rendering

- **Chrome `--headless --dump-dom`** (local Chrome 158; `smoke`):
  - `google-chrome --headless --disable-gpu --no-first-run --user-data-dir=<tmp> --virtual-time-budget=5000 --dump-dom URL` produced the JS-injected DOM in about 1.4 s.
  - No waits on selectors, no scrolling (lazy content), no `<details>` expansion, no shadow DOM.
  - Feeds family 1 by writing the DOM to a file, then running the same extractor command.
  - The cheapest escalation path and the obvious first benchmark row for "JS-rendered" corpus items (Next.js App Router, Confluence Scroll Viewport).
- **Playwright:**
  - Python (v1.65.3) and Node (v1.66.0) share one engine. The Python wheel (54 MB) bundles a Node driver (`gh` / PyPI).
  - `channel="chrome"` reuses the installed Chrome, so no browser download is needed.
  - Over `--dump-dom` it adds `wait_for_load_state("networkidle")`, scrolling, clicking or expanding collapsed sections, and `page.evaluate` for in-page fixes (for example, injecting icon text from computed CSS `::before` content, which is only possible in a live browser).
  - **Python vs Node:** the orchestrator is Python, so Python Playwright avoids a second runtime for the browser path.
  - **JS extractors in the browser:** Defuddle or Readability could also be injected into the page with `page.add_script_tag`, which removes the jsdom step.
- **crawl4ai** (Apache-2.0, 89k stars):
  - Bundles Playwright and produces Markdown through a **vendored html2text fork** (`code`: `markdown_generation_strategy.py` imports `.html2text.CustomHTML2Text`), plus optional `PruningContentFilter`/BM25 for "fit_markdown".
  - Its dependencies include **`patchright` and `playwright-stealth`** (PyPI `requires_dist`). That is anti-detection tooling, outside the map's "no evasion" policy, and heavyweight.
  - Use it as a reference for ideas only. Not shortlisted.
- **Scrapling** (BSD-3, about 109k stars): a scraping framework with stealth fetchers. Out of policy for the same reason; not evaluated further.

### Family 3: remote ceilings (benchmark only)

- **Jina Reader** (`https://r.jina.ai/<url>`; open-source repo <https://github.com/jina-ai/reader>, Apache-2.0):
  - **Limits** (`docs`, <https://jina.ai/reader/>): keyless **20 RPM**; a free API key comes with 10M tokens. The keyed RPM is shown as 500 in the Reader table and 100 in the FAQ, so it is ambiguous.
  - **Useful headers:** `X-Engine` (`direct` or browser, the default), `X-Retain-Images`, `X-With-Generated-Alt` (vision captions; disable it for a fair ceiling), `X-Target-Selector`, `X-Remove-Selector`, `X-Respond-With: readerlm-v2`.
  - Past table and selector bugs are all closed ([#74](https://github.com/jina-ai/reader/issues/74), [#150](https://github.com/jina-ai/reader/issues/150)).
- **Firecrawl** (<https://github.com/firecrawl/firecrawl>, repo **AGPL-3.0**):
  - **Free plan** (`docs`, <https://www.firecrawl.dev/pricing>): **1,000 credits a month**, `/scrape` = 1 credit per page, 10 scrapes per minute, 2 concurrent requests. Needs an account and API key.
  - `onlyMainContent` gives main-content mode.
  - **Terms:** I found no clause restricting benchmarking, but the full ToS was not read **(unverified)**. Read <https://firecrawl.dev/terms-of-service> before running it.
- **Others, not checked:** Cloudflare Browser Rendering `/markdown` (claimed by mdream to use mdream internally), Spider Cloud, Crawl4AI Cloud. All **(unverified)**.
- **Privacy:** both services receive only the public corpus URLs. Never send private or intranet URLs, cookies or API keys from the corpus.

---

## Relevant upstream issues already filed

Useful for ticket 07 (upstream triage). State and date are from `gh search issues` on 2026-12-10.

### trafilatura (adbar/trafilatura)

| Issue                                                                                                                                 | State          | Matches our pattern                                            |
| ------------------------------------------------------------------------------------------------------------------------------------- | -------------- | -------------------------------------------------------------- |
| [#1208](https://github.com/adbar/trafilatura/issues/1208) Markdown: a heading in a list item swallows the item text                   | open           | list loss                                                      |
| [#811](https://github.com/adbar/trafilatura/issues/811) merges unrelated snippets on list/index pages                                 | open           | list handling                                                  |
| [#430](https://github.com/adbar/trafilatura/issues/430) text in inline-only divs lost                                                 | open           | silent partial loss                                            |
| [#518](https://github.com/adbar/trafilatura/issues/518) link section missed at bottom of page                                         | open           | trailing-section loss                                          |
| [#900](https://github.com/adbar/trafilatura/issues/900) 2.1→2.2 regression: extraction stops at first sibling block under `<article>` | closed         | trailing/middle-section loss (check whether it is fully fixed) |
| [#1187](https://github.com/adbar/trafilatura/issues/1187) code blocks laid out as line-number tables come out as tables               | open           | code fidelity (MkDocs/Pygments)                                |
| [#1136](https://github.com/adbar/trafilatura/issues/1136) Markdown/text: code with children, indentation, table captions              | open           | code/table fidelity                                            |
| [#388](https://github.com/adbar/trafilatura/issues/388) image Markdown not included                                                   | open (old)     | inline images                                                  |
| [#173](https://github.com/adbar/trafilatura/issues/173) extract inline structured data from `<body>`                                  | open           | JSON-LD metadata                                               |
| [#1228](https://github.com/adbar/trafilatura/issues/1228) cookie banner returned as main text when readability fallback runs          | open           | wrong boundary                                                 |
| [#4](https://github.com/adbar/trafilatura/issues/4) list of smaller extraction bugs                                                   | open (meta)    | —                                                              |
| [#1019](https://github.com/adbar/trafilatura/issues/1019) heading permalink anchors end up in output                                  | closed (2.4.0) | self-anchor links                                              |
| [#1083](https://github.com/adbar/trafilatura/pull/1083) Markdown: language hints on code blocks                                       | merged (2.4.0) | code language hints                                            |

**No existing trafilatura issue found** for these. They are candidates for new reports with our reduced fixtures:

- (a) table cells whose only content is SVG, `<img alt>`, a CSS icon or a class marker;
- (b) `\xa0` preserved in `<pre>`;
- (c) a modified-date field (htmldate already supports it via `original_date=False`);
- (d) empty output on Next.js App Router, Zensical/MkDocs-Material and Confluence Scroll Viewport pages;
- (e) WordPress comment metadata and `<pre>` inside comments.

These were searched with title and body keywords; GitHub search rate limits cut a few queries short, so re-check before filing.

### defuddle (kepano/defuddle)

| Issue                                                                                                                                 | State  | Relevance              |
| ------------------------------------------------------------------------------------------------------------------------------------- | ------ | ---------------------- |
| [#565](https://github.com/kepano/defuddle/issues/565) link-only lists in a wrapper div removed as navigation                          | open   | list loss              |
| [#428](https://github.com/kepano/defuddle/issues/428) short instructions removed as navigation                                        | open   | partial loss           |
| [#547](https://github.com/kepano/defuddle/issues/547) layout tables not unwrapped                                                     | open   | tables                 |
| [#395](https://github.com/kepano/defuddle/issues/395) loses table headings and adjacent images on Quarto pages                        | open   | tables/images          |
| [#502](https://github.com/kepano/defuddle/issues/502) SVG figures in `<object>` removed                                               | open   | SVG/images             |
| [#532](https://github.com/kepano/defuddle/issues/532) SVG under a CSS mask disappears                                                 | open   | SVG icons              |
| [#499](https://github.com/kepano/defuddle/issues/499) blank line after every line in code blocks                                      | open   | code                   |
| [#526](https://github.com/kepano/defuddle/issues/526) Pygments line numbers end up in code blocks                                     | open   | code (MkDocs)          |
| [#493](https://github.com/kepano/defuddle/issues/493) literal `&nbsp;` text turned into a character reference                         | open   | NBSP handling          |
| [#346](https://github.com/kepano/defuddle/issues/346) content in `data-component-part` under `role="list"` silently dropped           | open   | list loss (docs sites) |
| [#352](https://github.com/kepano/defuddle/issues/352) colon-bearing ids (React streaming SSR) made it fall back to the whole `<body>` | closed | Next.js SSR            |
| [#465](https://github.com/kepano/defuddle/issues/465) table header rows removed by class selectors (Pandoc, Quarto, MS Learn)         | closed | tables                 |

### mozilla/readability

| Issue                                                                                                                                           | State | Relevance      |
| ----------------------------------------------------------------------------------------------------------------------------------------------- | ----- | -------------- |
| [#1048](https://github.com/mozilla/readability/issues/1048) data table reduced to rows without `<table>` when cells hold 25+ characters         | open  | tables         |
| [#1036](https://github.com/mozilla/readability/issues/1036) data tables removed when a class contains "header"                                  | open  | tables         |
| [#775](https://github.com/mozilla/readability/issues/775) `<table>` mistakenly trimmed                                                          | open  | tables         |
| [#764](https://github.com/mozilla/readability/issues/764) table of images with links removed                                                    | open  | image tables   |
| [#745](https://github.com/mozilla/readability/issues/745) large dot-point list discarded                                                        | open  | list loss      |
| [#709](https://github.com/mozilla/readability/issues/709) don't replace `<br>` inside `<pre>`                                                   | open  | code           |
| [#930](https://github.com/mozilla/readability/issues/930), [#984](https://github.com/mozilla/readability/issues/984) hidden text passed through | open  | hidden content |

### Converters

- **markitdown:** [#2536](https://github.com/microsoft/markitdown/issues/2536) (table header row lost after `<caption>`/`<colgroup>`), [#2438](https://github.com/microsoft/markitdown/issues/2438) (pipes in cells).
- **JohannesKaufmann/html-to-markdown:** [#204](https://github.com/JohannesKaufmann/html-to-markdown/issues/204), [#185](https://github.com/JohannesKaufmann/html-to-markdown/issues/185), [#224](https://github.com/JohannesKaufmann/html-to-markdown/issues/224).
- **htmd and turndown:** no open issues matching our patterns were found.

---

## Combination patterns

1. **DOM pre-pass (webharvest-owned, Python/lxml), run before every extractor.**
   - Map `svg[aria-label|title]` and `[role=img][aria-label]` to text.
   - Map `img[alt]` inside table cells to alt text (or keep `![alt](src)`).
   - Map class markers (`/(^|-)(tick|check|checked|yes|cross|no)(-|$)/`, `td.checked`) to `✓` / `✗`.
   - Unwrap `<details>`.
   - Strip `a.headerlink` and self-anchor permalinks.
   - Replace `\xa0` with a space inside `<pre>`.
   - Rewrite `href="#x"` to keep the in-page anchor.

   This targets the patterns that no extractor fixes. Benchmark every config both with and without the pre-pass.

2. **Boundary + converter.** Use Readability or Defuddle (HTML output: run defuddle `parse` without `--markdown`, or with `--json` and read `content`) or readability-lxml to choose the subtree. Then convert it with `htmd`, Go `html2markdown`, xberg `html-to-markdown` or pandoc.
3. **Selector-scoped full-page conversion.** Use `html2markdown --include-selector "main, article, [role=main]"` or a Python pre-scope, then a full-page converter. This is a cheap, heuristic-free baseline, and probably robust on docs themes (Zensical/MkDocs-Material/RTD) where scoring heuristics return empty output.
4. **Metadata separate from body.**
   - trafilatura (`bare_extraction`) gives title, author, sitename and published date.
   - `htmldate.find_date(original_date=False)` gives the modified date (`smoke`: correct).
   - extruct gives raw JSON-LD and OpenGraph (for example `author[]` and `dateModified`).
   - Any body extractor can then be used.
5. **Loss detector from a superset.** Run a full-page converter scoped to `main`/`article`; its text set is a superset of the true content. Any substantial block (list, table, heading section) present there but missing from the main-content output is flagged as "possible extraction loss" in diagnostics. This feeds the map's extraction-loss detector.
6. **Headless escalation.** Use `--dump-dom` (or Playwright with `channel="chrome"`) to get the DOM, then the same pipeline as for static HTML. Trigger it when the static extraction is empty or very short, or when SSR markers are present.

---

## Recommended benchmark shortlist

Ten configs: 8 local and 2 remote ceilings. "PP" means run with and without the webharvest DOM pre-pass (pattern 1). I would also derive one ensemble row from the component outputs without extra runs (see the end of this section).

| #   | Config                                                                                                                | Family        | Why                                                                                                                                                                                                      |
| --- | --------------------------------------------------------------------------------------------------------------------- | ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | **trafilatura 2.4.0** `--markdown --with-metadata --links --images --formatting` (± `--recall`)                       | 1, MC         | Baseline. 2.4.0 claims fixes for several of our patterns; measure them. Local 2.3.1 must be upgraded (`uv tool upgrade trafilatura`).                                                                    |
| 2   | **defuddle 0.19.x** `parse --markdown --json`                                                                         | 1, MC         | Strongest main-content contender on the smoke test; active; JSON exposes `schemaOrgData`.                                                                                                                |
| 3   | **@mozilla/readability + turndown + @joplin gfm** (Node script)                                                       | 1, MC → FP    | The reference Readability boundary (Firefox Reader View lineage). Compare it with defuddle's "more forgiving" claim.                                                                                     |
| 4   | **readability-lxml → xberg `html-to-markdown`** (in-process Python)                                                   | 1, MC → FP    | Pure-Python stack, no subprocess. Tests whether a better converter (SVG `aria-label`, code language, meta frontmatter) on a Readability boundary beats trafilatura.                                      |
| 5   | **Selector scope (`main, article, [role=main]`, else `body`) → `htmd`** (`--ignored-tags head,script,style,noscript`) | 1, FP         | Heuristic-free boundary plus the fastest converter (about 4 ms). Expected to win on docs themes and SSR pages where scoring heuristics return empty output; also the loss-detector superset (pattern 5). |
| 6   | **mdream `--preset minimal`**                                                                                         | 1, FP/MC-lite | Newest serious contender: Rust core, active, light boilerplate removal, absolutised links.                                                                                                               |
| 7   | **markitdown 0.1.10** (full page)                                                                                     | 1, FP         | Current fallback in `harvest_web.py`; the recall reference ("nothing dropped, but noisy").                                                                                                               |
| 8   | **Chrome `--dump-dom` → best two of rows 1–6** (applied to JS-flagged corpus items only)                              | 2             | Measures how much JS rendering recovers (Next.js App Router, Confluence Scroll Viewport). Playwright only if dump-dom proves insufficient (lazy or collapsed content).                                   |
| 9   | **Jina Reader** `r.jina.ai` (default browser engine, `X-With-Generated-Alt` off)                                      | 3, ceiling    | Keyless, 20 RPM, enough for the corpus.                                                                                                                                                                  |
| 10  | **Firecrawl** `/scrape` with `onlyMainContent: true`                                                                  | 3, ceiling    | Free plan of 1,000 credits a month; needs an account. Read the ToS first.                                                                                                                                |

**Derived row (no extra runs):** body from the winner of rows 2–6, plus metadata from trafilatura, plus `htmldate(original_date=False)`, all after the pre-pass. This is the probable shape of the ticket 06 strategy.

**Optional extra rows** (all already local or cheap):

- pandoc 3.14 `-t gfm-raw_html` as a second full-page converter;
- Go `html2markdown --plugin-table --include-selector`, as an alternative to row 5 if a single static binary with built-in selectors is preferred over a Python pre-scope;
- docling, as a semantic-layering reference only, because of its 5.9 GB footprint and dropped image URLs.

**Explicitly excluded:**

- newspaper4k (plain text only);
- @postlight/parser and ReadabiliPy (stale);
- go-trafilatura (same algorithm as row 1);
- go-shiori/go-readability (archived);
- crawl4ai and Scrapling (stealth dependencies, out of policy);
- ReaderLM-v2 (CC-BY-NC, GPU) and MinerU-HTML (GPU/vLLM; revisit only if every heuristic config fails on boundary detection);
- spider-rs transformations (coupled to the crawler).

**Setup notes for ticket 05:**

- Pin versions (npm/uv lockfile in the benchmark directory).
- Do not use `/usr/bin/html2text`: it is the plain-text C++ tool. Use `python -m html2text` only if needed.
- htmd-cli 0.5.6 pins htmd 0.5.6. Either build a tiny wrapper on htmd 0.7.0 or accept 0.5.6.
- xberg's Rust CLI needs rustc ≥ 1.99; the Python lib works now.
- Score both raw-extractor and pre-pass variants so the upstream reports in ticket 07 can be attributed correctly.

---

## Appendix: smoke fixture and raw results

The fixture is one synthetic page I wrote (not third-party content). It contains:

- a nav `ul`;
- an H1 with a `¶` headerlink, and an HTML byline "By Grace Hopper";
- a nested `ul`;
- a 5-column table whose PostgreSQL row has checkmarks as inline `<svg aria-label="Yes">`, `<img alt="Yes">`, `<span class="icon--tick">` and `<td class="checked">`;
- an inline `<img alt="DIAGRAM-ALT …">`;
- `<pre><code class="language-python">` with `&nbsp;` indentation;
- an in-page `#features` link;
- a `<details>` block, a `display:none` block, and a trailing "What's new" list;
- a footer;
- JSON-LD (`datePublished` 2025-01-10, `dateModified` 2026-11-02, author "Ada Lovelace") and `article:modified_time` meta.

In the table:

- **+** marker present, **−** absent.
- **`Yes`** = a checkmark survived as text or alt.
- **mod** = 2026-11-02 present in the output.
- **NBSP** = `\xa0` left in the output.
- **nav** = nav or footer boilerplate present.

| Config                                  | lists + nested | trailing section | `<details>`      | CSS-hidden | inline img alt       | code lang | NBSP  | `Yes` (any) | SVG `Yes`        | icon/class ticks | mod               | nav         | ms/call (cold) |
| --------------------------------------- | -------------- | ---------------- | ---------------- | ---------- | -------------------- | --------- | ----- | ----------- | ---------------- | ---------------- | ----------------- | ----------- | -------------- |
| trafilatura 2.3.1                       | +              | +                | +                | −          | +                    | −         | left  | −           | −                | −                | −                 | −           | ≈380           |
| trafilatura 2.4.0                       | +              | +                | +                | −          | +                    | +         | left  | −           | −                | −                | −                 | −           | (uvx)          |
| defuddle 0.19.13                        | +              | +                | +                | −          | +                    | +         | clean | +           | −                | −                | − (only in JSON)  | −           | ≈460           |
| readability + turndown-gfm              | +              | +                | +                | −          | +                    | −         | left  | +           | −                | −                | −                 | −           | ≈950           |
| readability-lxml + markdownify          | +              | +                | +                | −          | +                    | −         | left  | +           | −                | −                | −                 | −           | —              |
| newspaper4k (text)                      | +              | **−**            | +                | +          | **−**                | −         | clean | −           | −                | −                | −                 | −           | —              |
| markitdown 0.1.9                        | +              | +                | +                | +          | +                    | −         | left  | +           | −                | −                | −                 | +           | ≈1,400         |
| docling 2.144                           | +              | +                | +                | −          | alt only, **no src** | −         | clean | +           | −                | −                | −                 | −           | ≈7,300         |
| pandoc 3.1.3 gfm                        | +              | +                | +                | +          | +                    | −         | left  | +           | −                | −                | −                 | +           | ≈440           |
| html2text (py, Debian 2024.2.26)        | +              | +                | +                | +          | +                    | −         | clean | +           | −                | −                | −                 | +           | ≈110           |
| xberg html-to-markdown 4.0.1 (py)       | +              | +                | + (bold summary) | −          | +                    | +         | left  | +           | **+** (data URI) | −                | **+** (meta)      | footer only | —              |
| htmd-cli 0.5.6                          | +              | +                | +                | +          | +                    | +         | left  | +           | −                | −                | leaks raw JSON-LD | +           | ≈4             |
| Go html2markdown 2.5.2 `--plugin-table` | +              | +                | +                | +          | +                    | +         | left  | +           | −                | −                | −                 | +           | —              |
| mdream 2.2.1 (default)                  | +              | +                | +                | +          | +                    | +         | left  | +           | −                | −                | −                 | +           | ≈80            |
| mdream 2.2.1 `--preset minimal`         | +              | +                | +                | −          | +                    | +         | left  | +           | −                | −                | −                 | −           | ≈80            |
| node-html-markdown 2.0.0                | +              | +                | +                | +          | +                    | +         | left  | +           | −                | −                | −                 | +           | —              |

Times are a single cold invocation on this laptop and include interpreter or Node startup. They are indicative only.

Repo, release and licence data came from `gh api repos/<o>/<r>`, `/releases?per_page=2` and `/commits?per_page=1`, plus the npm, PyPI, crates.io and Hugging Face APIs, all on 2026-12-10.
