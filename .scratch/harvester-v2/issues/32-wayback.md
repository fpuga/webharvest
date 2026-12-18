# Wayback

Type: task (AFK)
Status: open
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

## Comments

**2026-12-16, from [ticket 25](25-port-prepass.md).**

- **Links in a capture.** A harvested capture's links are resolved against its Wayback URL. On an `id_` capture, a relative link becomes an archived URL (`https://web.archive.org/web/<time>id_/https://host/images/x.png`): `webharvest.url.resolve` keeps the `//`, which `urljoin` would break. A root-relative link becomes `https://web.archive.org/<path>`, which leads nowhere; a browser on the capture does the same. Decide here whether to rewrite either form back to the original site.
- **The scorer.** `bench/scoring.py` resolves with `webharvest.url.resolve` too, so a Wayback case can assert links or images, relative or absolute in the output. No assertion does today.

**2026-12-17, from [ticket 38](38-skill-for-page.md).** Once 38 has written `skills/webharvest/SKILL.md`, this slice updates it in its own commit for what it adds (`--wayback`: when to ask for it, and how to read a harvest that came from the Wayback Machine), as `AGENTS.md` requires when a change alters a documented fact. If this slice lands before 38, leave the skill to 38.

**2026-12-18, from [Access options](20-access-options.md).** archive.org's `PoliteFetcher`: **3 s between the starts of two requests to any `*.archive.org` host**, one budget for the lookup and the `id_` capture, a constant in `wayback.py` with no flag or variable, kept out of `--help`. The fetch rules of [30](30-politeness-robots.md) apply on top: the 60 s deadline, and one retry on 429/503 with `Retry-After` of 60 s or less, its wait holding back all of archive.org. `--help` is getting a layout of its own in [Progressive disclosure for `--help`](42-help-progressive-disclosure.md); ideally settled before this slice adds `--wayback`'s text.

**2026-12-18, from [Progressive disclosure for `--help`](42-help-progressive-disclosure.md).** Once [Help topics and a short `--help`](43-help-topics.md) lands, `--help` has two layers: a short `--help` per command, with a line cap measured at 80 columns, and `webharvest help <topic>` (`output`, `diagnostics`, `text-pages`). Land after it. This slice's flags and configuration rows go in its command's `--help`, raising the cap in the same commit with the human's approval (42, decision 6); what it adds for reading a result (new diagnostic codes, frontmatter fields) goes to `webharvest help diagnostics` or `webharvest help output`, a new topic only when the case asks for one (42, decision 2).
