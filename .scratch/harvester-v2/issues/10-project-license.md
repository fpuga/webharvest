# Choose the project license

Type: grilling
Status: resolved
Blocked by: —
Label: wayfinder:grilling

## Question

Which license does `webharvest` take, given it will be a **public** repo on the human's personal GitHub account (see [Package scaffolding decisions](08-scaffolding-decisions.md) #14)? Weigh MIT (redmine-cli's choice) against alternatives (Apache-2.0, a copyleft license…), the licenses of the extractors it calls in-process vs. via subprocess (trafilatura Apache-2.0, markitdown MIT, others from the benchmark shortlist), and the status of the committed corpus material (`corpus/manifest.yaml` URLs and assertions, hand-reduced HTML fixtures derived from third-party pages, which will be linked from upstream issues). Output: the `LICENSE` file choice, the `license` field for `pyproject.toml`, and whether fixtures/manifest need a separate note. Should be resolved before the first upstream issue that links fixtures.

## Answer

Grilled with the human on 2026-12-20, one question at a time. Not legal advice: the readings of each license below are the agent's, marked where unverified.

### Facts checked

- **Runtime dependencies are all permissive** (installed metadata, `uv tree --no-dev --no-group bench`): MIT (beautifulsoup4, markdownify, anyio, h11), BSD-3 (httpx, httpcore, lxml, idna), BSD (webencodings), Apache-2.0 (playwright), MPL-2.0 (certifi via httpx). Every option weighed (MIT, Apache-2.0, GPLv3, LGPLv3, AGPLv3, EUPL-1.2) can take them, so **the dependencies don't decide the license**, and in-process vs. subprocess doesn't matter.
- **Bench-only**: chardet (LGPL, via readability-lxml) and the Node extractors (MIT) are outside the wheel and not redistributed.
- **trafilatura moved from GPLv3 to Apache-2.0** in v1.8.0 (commit `c7e00f3`, 2024-03-20, read in the local clone); its reason is unverified.
- **No third-party code is copied into the repo** (`git grep` for adapted/copied/ported/vendored: the only "Ported from" is `prepass.py`, from the bench's own prototype), so no third-party `NOTICE` is owed: Apache §4(d) binds whoever redistributes an Apache work, and installed dependencies carry their own licenses in their `dist-info`.
- **Committed third-party material**: 4 fixtures in `tests/fixtures/` (680–1152 bytes, each names its corpus case), the expected strings in `corpus/manifest.yaml`, repeated as assertion targets in `bench/RESULTS.md` and `bench/results/*.json`; no extracted pages. None is in the wheel.
- **Tooling**: `uv_build` (`>=0.13.13,<0.14`) writes PEP 639 `License-Expression` and copies `license-files` into `dist-info/licenses/` (built in the scratchpad, then on the real package: wheel and sdist carry `LICENSE` and `NOTICE`). ruff's `CPY001` is stable since 0.16.0. The Agent Skills specification (agentskills.io/specification, read 2026-12-20) defines an optional `license` frontmatter field ("License name or reference to a bundled license file").

### Usage weighed

CLI run by agents (today, any license), redistribution inside a bundle, library use (`import webharvest`, the future case: GPL/AGPL would require the importing program to be GPL-compatible, per the FSF's reading for Python, contested), a wrapping service (only AGPL/EUPL reach it; EUPL's network reach and its linking interpretation unverified), code moving to or from upstream (trafilatura, htmldate, readability-lxml are Apache). MPL-2.0 was raised as the better weak-copyleft fit for Python than LGPLv3.

### Decisions

1. **Permissive** (the human): adoption over reciprocity; copyleft would hinder the library use, and only AGPL/EUPL would cover the closed-service case, at the highest adoption cost.
2. **Apache-2.0** over MIT (the human): explicit patent grant and contribution clause (§5) before the repo goes public; code from the Apache extractor ecosystem absorbed without mixing licenses. Reimplementing a rule (trafilatura#1221) carries no license; copying code would.
3. **Copyright holder: Francisco Puga <correo@franciscopuga.es>** (the human), consistent with [Package scaffolding decisions](08-scaffolding-decisions.md) #14.
4. **Third-party excerpts get one note** (the human): a "License" section in `README.md` owns it (excerpts in fixtures and manifest, repeated in `bench/`, remain their owners', kept only to reproduce extraction failures, removed on request by mail); `tests/fixtures/README.md` and `corpus/README.md` link to it. REUSE rejected as heavy for 4 fixtures and a YAML; trigger: third-party material grows.
5. **No per-file headers** (the human): `CPY` stays ignored, its comment updated. Trigger for headers in `src/` only: library use in which single modules get copied out.
6. **Files** (the human, all three proposals): `LICENSE` the apache.org text unmodified (202 lines, appendix included, sha256 `cfc7749b…3d30`); `NOTICE` with the copyright line (travels with every redistribution, §4d); `pyproject.toml` `license = "Apache-2.0"`, `license-files = ["LICENSE", "NOTICE"]`, author email, no `License ::` classifier (PEP 639), `Private :: Do Not Upload` kept; `license: Apache-2.0` in `SKILL.md`'s frontmatter, for a skill distributed alone.

Applied in this session (the human's choice): commit `chore: license under Apache-2.0`. Format, lint and the default suite pass (1170 tests, 100 % coverage); `uv lock --check` passes.

**Revisit trigger**: code copied verbatim from an Apache project with a `NOTICE` → keep its notice and add its attributions to `NOTICE`.
