# Wayback

Type: task (AFK)
Status: resolved
Blocked by: 30
Label: wayfinder:task

## Question

Add the opt-in Wayback Machine fallback.

Read first: `.scratch/harvester-v2/map.md`, [ADR 0001](../../../docs/adr/0001-package-seams.md) (module map, ports, naming convention) and the Answer of [Design the package seams](12-package-seams.md); [Output contract](04-output-contract.md) "Wayback"; [Access options](20-access-options.md) (archive.org's rate limit).

Scope:

- `wayback.py`: `Wayback(fetcher).capture(url) -> Capture(wayback_url, captured_at, response)`, `WaybackUnavailable(detail)`; its own `PoliteFetcher` instance towards archive.org.
- `harvest`: applied to every URL that would end `failed` and to `robots_disallowed`; `[original, wayback]` or `[original, wayback_unavailable]`; `wayback_url` and `captured_at` in the frontmatter; discovery never follows links from captures.
- `cli.py`: `--wayback`, `WEBHARVEST_WAYBACK`.
- Tests with `FakeFetcher`; latest capture only (choosing a date is fog).

## Answer

Built on 2026-12-20, AFK, test-first (`/tdd`) at the seams ADR 0001 and `docs/contributors/testing.md` fix: `Wayback.capture`, `PoliteFetcher` and `url.resolve` as `unit` with `FakeFetcher` and `FakeClock`, the fallback through `harvest` with `FakeFetcher` and `tmp_path`, `Frontmatter` and `OutputDir`, the flag through `cli.main` against `pytest-httpserver`. No decision of 04, 12, 20, 29, 30 or 42 was reopened. The human then decided the two points left to them (under "For the human", 2026-12-20) and approved the live probe; their answers were folded into the commits, history rewritten.

Commits (after `2c4c663`): wayback, harvest (with the capture's links in `url.py` and the bench re-baseline), refactor of `config`, cli and help topics, skill, glossary, this ticket.

### What the package has now

- **`wayback.py`** (new): `Wayback(fetcher).capture(url) -> Capture(wayback_url, captured_at, response)`; `WaybackUnavailableError(detail)`; `Wayback.politely(fetcher, clock)`, its own `PoliteFetcher` at `MIN_INTERVAL_S = 3.0`, in which every `*.archive.org` host shares one turn (lookup, capture, a capture's images; a short `Retry-After` holds back all of them). The lookup is `https://archive.org/wayback/available?url=<url>` with no timestamp, which names the latest capture; the capture is fetched as `https://web.archive.org/web/<timestamp>id_/<URL as archived>` and gated like a page; the lookup is gated too, except for its type (JSON).
- **`harvest`**: `HarvestRequest.wayback`. Once a page's record is done, one that is `failed`, or skipped with `robots_disallowed`, is looked up (`_falls_back`). A capture is extracted by media type as a static page is, never rendered; its record keeps the live site's `final_url`, `http_status` and diagnostics, then `wayback` (`captured 2024-07-12T14:51:19Z, <wayback_url>`) and the capture's extraction's diagnostics; the frontmatter gains `wayback_url` and `captured_at` after `fetched_at`. No capture, or one without content: `failed`, the live diagnostics then `wayback_unavailable`.
- **`wayback_unavailable` details**: `no capture in the Wayback Machine`; `archive.org lookup: <code>: <detail>`; `archive.org lookup: an answer that does not describe a capture`; `capture <id_ URL>: <code>: <detail>` (fetch, gate or `no_content`); `the latest capture, of <date>, archived a 404 status`; `an archive.org URL: not looked up`.
- **`cli.py` and `config.py`**: `--wayback`/`--no-wayback`, `WEBHARVEST_WAYBACK` (yes/no, default off). `webharvest help diagnostics` gains both codes and a paragraph on what a page from the Wayback Machine keeps; `webharvest help output` the two frontmatter fields and the slug of such a page. The 3 s stay out of `--help` (20, decision 1).
- **Skill**: when to pass `--wayback`, how to read a page with `wayback`, rows for both codes; the archived-copies section asks for `--wayback` instead of building `id_` URLs by hand.
- **Links of a capture** (the human's option (c)): `url.resolve` keeps a URL without a host inside the archive when the base is a capture (`url.CAPTURE`, `/web/<moment>[flag]/<http(s) URL>`): relative and root-relative links and images become `https://web.archive.org/web/<moment>id_/<URL on the site>`; absolute and protocol-relative ones are left to RFC 3986. It applies to every page served from the Wayback Machine, `id_` URLs asked for directly included, and to the bench's scorer.
- **Docs**: `architecture.md` (seam, flow, module map), `CONTEXT.md` ("Capture"), `corpus/README.md` (the scorer's resolution).

### Choices this ticket left open

1. **`WaybackUnavailableError`**, not the Scope's `WaybackUnavailable`: ruff's `N818` and every other exception of the package end in `Error`.
2. **The availability API, as `corpus/capture.py` uses it**: its answer's shape (`archived_snapshots.closest` with `url`, `timestamp`, `status`) is checked only against the lookups `capture.py` stored in `corpus/snapshots/*/meta.json` on 2026-12-11: 43, 31 with a capture, every one with `status` `"200"` (counted 2026-12-20); `capture.py` stores only those three fields, so the `available` flag the code also reads is from archive.org's documentation **(unverified)**. Live (below): without a timestamp it named a capture of 2025-10-06 where `timestamp=20240712` named the corpus' 2024-07-12 one, as "latest" predicts (whether no later capture exists was not checked); and it can answer `archived_snapshots: {}` for a page it has.
3. **A capture that archived an error status** (the API's `status` starts with 4 or 5) is not fetched; any other is fetched and gated, so a capture the Wayback Machine serves with an error status fails with `http_error` in its detail.
4. **A capture is never rendered**: Chrome would load its subresources from archive.org without the 3 s turn, and its scripts would ask archive.org for paths that do not exist there.
5. **A capture's images go through the `Wayback`'s fetcher** when images are downloaded (`OutputDir.page_files(url, downloader=…)`), so the ones inside the archive take archive.org's turn; images on other hosts take it too (slower, never faster).
6. **archive.org's own URLs are not looked up** (`corpus/capture.py` skips them too), and archive.org's `robots.txt` is not read: the lookup is an API, and 04 says the site's `robots.txt` governs only its host.
7. **A capture that redirects** (to another URL or moment) is the one it ends at: `wayback_url` is the final URL, `captured_at` its timestamp.
8. **The slug** of a page from the Wayback Machine is its live `final_url`'s, or its `url`'s when the site gave no response (robots, a network failure). `fetched_at` is when the Wayback step started.
9. **`PoliteFetcher(inner, min_interval, clock, *, turn_of=host)`**: it takes the `Clock` instead of `sleep` and `monotonic` (30 kept the Scope's signature; a fifth argument trips ruff's `PLR0913`), and `turn_of` names which requests share a turn.

### Known limits

- A `web.archive.org` URL the agent asks for directly goes through the harvest's own `PoliteFetcher` (1 s per host), not through archive.org's 3 s turn; and images on other hosts fetched for a capture do not count in the harvest's own turn for that host. Both need the two `PoliteFetcher`s to share turns; revisit if a run shows archive.org throttling or a host complaining.
- **The availability API misses captures at times** (live, below): `wayback_unavailable` with `no capture in the Wayback Machine` may be wrong, and the skill says to retry it once later. Revisit trigger: agents report such misses in real runs; then fall back on the CDX API (`web.archive.org/cdx/search/cdx`, the last capture with status 200), one more request in archive.org's turn.
- `harvest.py` is 363 lines; 31's discovery will take it past the 400 of the subpackage trigger (python-code-guidelines).

### Verified

- `./scripts/format.sh --quiet`, `./scripts/lint.sh --all`: clean. `./scripts/test.sh`: all passed, coverage 100 % (gate 96 %). Measured with `COLUMNS=80 uv run webharvest … | wc -lw`: `page --help` 58 → 62 lines (376 words), within the new cap of 70; `webharvest --help` 29, `help output` 52, `help diagnostics` 70.
- `bench verify` after the change to `url.resolve`: 20 outputs of the two Wayback cases changed (longer link and image URLs), no assertion moved; re-baselined with `bench run`, then "results.json is up to date" (`RESULTS.md` changes only in its timings).
- Link kinds in the main content of the corpus' two `id_` captures (`webharvest.dom.parse` + `DEFAULT_MAIN_CONTENT`, 2026-12-20): ApexSQL product, `<a>` 78 absolute / 66 root-relative / 31 relative, `<img>` 1 / 13 / 27; ApexSQL KB switches, `<a>` 7 / 38 / 0, `<img>` 0 / 12 / 0 (and one protocol-relative).
- **Live, 2026-12-20**, `webharvest page --wayback --log-level info https://knowledgebase.apexsql.com/apexsql-diff-command-line-interface-cli-switches/`:
  - First run (15:34 UTC, 11.5 s, exit 1): the site's `robots.txt` answered an AWS WAF challenge (`challenge`, `robots.txt: AWS WAF …`), and the lookup answered no capture: `[challenge, wayback_unavailable]`.
  - Three lookups with `curl` about 1.5 h later, 3 s apart: the same URL named a capture of 2025-10-06 (`status` `"200"`, `available` `true`, the fields the code reads), with `timestamp=20240712` the corpus' 2024-07-12 one, and the URL without its scheme the 2025 one again.
  - Second run (17:11 UTC, 11.5 s, exit 0, `waiting 2.4 s for archive.org` logged): `harvested`, `[challenge, wayback]`, frontmatter without `final_url` and `http_status`, `wayback_url` the `id_` URL, `captured_at` `2025-10-06T08:03:32Z`, title, author and dates read from the capture; 51 URLs inside the archive, among them the root-relative images, and no `https://web.archive.org/<path>` link. Two of the corpus case's four strings (`IgnoreWithNoCheck [iwnc]`, `UseDropAndCreateTables [udct]`) are in it; `/ignore_table_attributes:ico ifd ifc` and `/struct_sync_options:iddo ith sud` are not, perhaps because the page changed after 2024 **(unverified)**.

### For the human (answered 2026-12-20)

1. **The cap of `page --help`.** `--wayback` adds 4 lines (the option's 3, its configuration row 1; the usage line absorbed the flag pair): 62 against 60. Options: (a) raise the cap to 70, 42's rule (the measured length rounded up to the next ten), with room for 31's `crawl` options in their own command; (b) keep 60 and cut 2 lines of existing text: the option's help cannot go under 2 lines at argparse's 56-column help width with `default: off`, so it means rewording another option or dropping the yes/no sentence of the configuration block, which is contract text; (c) move the configuration block's explanatory lines to a topic, against `cli.md`'s rule that it stays in `--help`. **Recommended: (a), 70**. **Chosen: (a), 70**, folded into the cli commit.
2. **A capture's links.** Today `url.resolve` against the `id_` URL: a relative link or image stays inside the archive at the capture's moment and works; a root-relative one becomes `https://web.archive.org/<path>`, which serves nothing (66 links and 13 images on ApexSQL product, 38 links and all 12 images on ApexSQL KB); absolute ones stay on the live site. Options: (a) leave it, as the skill now explains; (b) rewrite relative and root-relative ones to the original site, which is often the dead one (that is why the page fell back) and downloads images from it; (c) resolve them against the original URL and keep them in the archive, `https://web.archive.org/web/<timestamp>id_/<absolute URL>`, as the Wayback Machine's own replay does for its links (the archive redirects to the nearest capture), absolute ones untouched. **Recommended: (c)**: every relative and root-relative image becomes downloadable and every link leads to the period page; a pre-pass step only for captures, with the skill's sentence on dead `web.archive.org` links removed. **Chosen: (c)**, built in `url.resolve` (above), folded into the harvest commit.
3. **`final_url` "always present"** (04, frontmatter): a page harvested from a capture after a network failure or `robots_disallowed` has no live response, so its frontmatter omits `final_url` and `http_status`, as for any field not found, and `webharvest help output` says the slug then comes from `url`. **Confirmed.**
4. **The live probe**: one URL, `webharvest page --wayback` on a page known dead with a capture, two requests to archive.org 3 s apart. **Approved**; run, with the results under "Verified".

### Changes the ticket did not ask for

- `PoliteFetcher` takes a `Clock` and `turn_of`; its locals renamed from `host` to `turn`, `polite.host` public.
- `config.Flags`: `resolve_settings(flags, environ)`, and `_yes_no` shared by the two yes/no settings.
- `OutputDir.page_files(url, *, downloader=None)`, for a capture's images.
- `harvest._no_content` shared by `_Content` and the Wayback step.
- "Capture" in `CONTEXT.md`.
- The skill's footer says `--wayback` was checked live, and its `wayback_unavailable` row says `no capture` is worth one retry (found live).

## Comments

**2026-12-16, from [ticket 25](25-port-prepass.md).**

- **Links in a capture.** A harvested capture's links are resolved against its Wayback URL. On an `id_` capture, a relative link becomes an archived URL (`https://web.archive.org/web/<time>id_/https://host/images/x.png`): `webharvest.url.resolve` keeps the `//`, which `urljoin` would break. A root-relative link becomes `https://web.archive.org/<path>`, which leads nowhere; a browser on the capture does the same. Decide here whether to rewrite either form back to the original site.
- **The scorer.** `bench/scoring.py` resolves with `webharvest.url.resolve` too, so a Wayback case can assert links or images, relative or absolute in the output. No assertion does today.

**2026-12-17, from [ticket 38](38-skill-for-page.md).** Once 38 has written `skills/webharvest/SKILL.md`, this slice updates it in its own commit for what it adds (`--wayback`: when to ask for it, and how to read a harvest that came from the Wayback Machine), as `AGENTS.md` requires when a change alters a documented fact. If this slice lands before 38, leave the skill to 38.

**2026-12-18, from [Access options](20-access-options.md).** archive.org's `PoliteFetcher`: **3 s between the starts of two requests to any `*.archive.org` host**, one budget for the lookup and the `id_` capture, a constant in `wayback.py` with no flag or variable, kept out of `--help`. The fetch rules of [30](30-politeness-robots.md) apply on top: the 60 s deadline, and one retry on 429/503 with `Retry-After` of 60 s or less, its wait holding back all of archive.org. `--help` is getting a layout of its own in [Progressive disclosure for `--help`](42-help-progressive-disclosure.md); ideally settled before this slice adds `--wayback`'s text.

**2026-12-18, from [Progressive disclosure for `--help`](42-help-progressive-disclosure.md).** Once [Help topics and a short `--help`](43-help-topics.md) lands, `--help` has two layers: a short `--help` per command, with a line cap measured at 80 columns, and `webharvest help <topic>` (`output`, `diagnostics`, `text-pages`). Land after it. This slice's flags and configuration rows go in its command's `--help`, raising the cap in the same commit with the human's approval (42, decision 6); what it adds for reading a result (new diagnostic codes, frontmatter fields) goes to `webharvest help diagnostics` or `webharvest help output`, a new topic only when the case asks for one (42, decision 2).

**2026-12-20, code review of this slice (standards and spec), fixed in its own commits, rewritten.** The human asked to fix every documented-standard finding but one (below), every smell, and one docstring the spec review found:

- **Standards.** `wayback.py`'s docstrings say "capture", not "archived page" (`CONTEXT.md`). `architecture.md`'s module map gives `url.py` the capture's URL. The cli commit's message says the cap went from 60 to 70 in that commit. A docstring line of `url.resolve` is wrapped.
- **Smells.**
  - `url.CaptureUrl` (moment, flag, archived URL; `parse`, `str`) is the one shape of a capture's URL: `url.resolve` replaces the archived URL in it, and `Wayback` reads the lookup's URL and the URL a capture ends at with it and writes the `id_` form from it. It replaces `url.CAPTURE` and `wayback.py`'s `CAPTURE_URL` and `SERVED_CAPTURE_URL`.
  - `_Closest` holds the `id_` URL, the date and `archived_status: int | None`, built once, so a timestamp that is no date raises where it is read; an error is `FIRST_ERROR_STATUS` or more, `gate.py`'s threshold.
  - `_date` takes only 14 digits. A capture that ends at a URL without a full, valid timestamp keeps the lookup's date (before, an invalid 14-digit one raised `ValueError` through `harvest`).
  - In `harvest`, the decode and the text-or-HTML choice are shared by the live page and the capture (`_kept_as_served`, `_dom`). `_Content` discards an empty page's files, builds its frontmatter and writes it, for both. `_find` looks a diagnostic up by its code.
  - `OutputDir(path, *, download_images)` and `page_files(url, *, downloader)`: the directory says whether images are downloaded and each page names its fetcher, `_Harvest.page_files` the site's, the Wayback step the `Wayback`'s. Before, a page's `downloader` was dropped silently when the directory did not download.
  - `FakeClock.clock`. The `_NOT_A_PAGE` alias is gone, a local `host` that hid `polite.host` is `hostname`, and the frontmatter's `captured_at` no longer uses `and`.
- **Spec.** `PoliteFetcher.honour_crawl_delay`'s docstring speaks of the turn, not the host.
- New tests: `CaptureUrl`; a lookup with a partial timestamp; captures of `302`, `-` and no status fetched; a capture ending at a URL without a full moment.
- **Not changed, by the human's choice:** no `BREAKING CHANGE:` footer on the cli commit, and its note that `TestSkill` fails until the next commit (the skill goes in its own commit, 38's comment). Not asked for either: the spec review's points that "discovery never follows links from captures" has nothing to apply to until 31 (its comment carries it), and that `webharvest help diagnostics` says `id_` where `url.resolve` keeps the base's flag (always `id_` under `--wayback`).
- Verified: `./scripts/format.sh --quiet` and `./scripts/lint.sh` clean; `./scripts/test.sh` passes with coverage 100 % at the wayback, harvest, config and skill commits, and at the cli commit fails only `TestSkill::test_names_every_diagnostic_the_help_documents`, as its message says; `bench verify`: "results.json is up to date".
