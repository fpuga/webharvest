# webharvest

Harvest web pages and documentation trees as faithful Markdown for LLM agents, without silent content loss, and say _why_ a page could not be harvested: HTTP status, DNS error, WAF or challenge page, JS-rendered content, or detected extraction loss.

> [!WARNING]
> **A prototype, unstable.** webharvest grew out of the needs of the LLM-wiki pattern (agents that build and keep a Markdown wiki from web sources), and those needs are still being explored. Until they are, anything may change between versions without deprecation: the command-line interface, the output format, the exit codes, the scope of the tool and even its name. It is not on PyPI.
>
> It is public so that its author's own agents can install it; no one else is known to use it. Its feedback comes from those agents' notes in their repositories, not from GitHub issues, until that changes.

`webharvest page` and `webharvest crawl` work; the way to v2 is planned in [`.scratch/harvester-v2/map.md`](.scratch/harvester-v2/map.md).

It replaces the `harvest_web.py` copies in `database-diff-tools` and in the `deep-research` agent skill.

## Install

Not on PyPI. Install it from this repository with [uv](https://docs.astral.sh/uv/), pinning a tag, since any version may break the previous one:

```bash
uv tool install git+https://github.com/fpuga/webharvest@v0.2.0a1   # on PATH as webharvest
uvx --from git+https://github.com/fpuga/webharvest@v0.2.0a1 webharvest --help   # without installing
uv tool install --editable .   # from a clone
```

It needs a Python that satisfies `requires-python` in `pyproject.toml` (uv fetches one if missing), and a local Chrome to render pages that need JavaScript.

## Usage

```bash
webharvest page https://example.com/docs/intro --out-dir harvest
webharvest crawl https://example.com/docs/ --out-dir harvest
```

`webharvest --help` and each command's `--help` are the reference for flags, environment variables, configuration precedence and exit codes; `webharvest help <topic>` explains how to read a result.

## Output

One Markdown file per page with a YAML frontmatter, a folder next to it for the images it saves (`data:` images always, web images with `--download-images`), and a `manifest.json` that says page by page what was obtained and what may be missing. `webharvest help` lists the topics that describe them.

## Using it from an agent

Tell the agent the command exists and that `webharvest --help` explains it, pointing to each command's `--help` and to `webharvest help <topic>`. The agent skill shipped in [`skills/webharvest/`](skills/webharvest/SKILL.md) adds the judgment: when to use it and what to do with each diagnostic. `./scripts/install.sh` links it into `~/.claude/skills/webharvest`; the CLI itself goes on `PATH` with the install command above.

## Design decisions

- **Explicit diagnostics.** A page that cannot be harvested is reported with its cause, never as empty output.
- **The extraction strategy comes from a benchmark** over a corpus of real problematic pages ([`corpus/`](corpus/README.md)), not from taste.
- **No challenge or captcha evasion.** A normal browser User-Agent, `robots.txt` respected, a per-host rate limit.
- **No configuration file.** Flags and `WEBHARVEST_*` environment variables, with the precedence flag > environment variable > default.
- **Logs are not diagnostics.** Per-page diagnostics are part of the output; logs on stderr are not.

## Development

```bash
./scripts/install.sh   # set up the virtualenv, node tools, pre-commit hooks and the skill link
./scripts/test.sh      # tests with coverage (--network for the live-internet tier)
./scripts/lint.sh      # lint and type check changed files (--all for everything)
./scripts/format.sh    # format changed files (--all for everything)
```

Contributor guides live in [`docs/contributors/`](docs/contributors/); agents start at [`AGENTS.md`](AGENTS.md).

## Why not…

- **trafilatura alone?** It drops lists, icon-only table cells and trailing sections without saying so, and its caller cannot tell an HTTP 403 from an empty page. See the [extractor landscape](.scratch/harvester-v2/research/02-extractor-landscape.md).
- **A remote extraction service (Jina Reader, Firecrawl)?** They are used only as a ceiling in the benchmark, never in the CLI.

## License

[Apache-2.0](LICENSE), with the attribution notices in [`NOTICE`](NOTICE).

Text quoted from third-party pages is not covered by this license: the hand-reduced HTML fixtures in [`tests/fixtures/`](tests/fixtures/README.md) and the expected strings in [`corpus/manifest.yaml`](corpus/README.md), which the benchmark results in `bench/` repeat. That text remains its owners', and is kept as short excerpts only to reproduce extraction failures. To have an excerpt removed, write to correo@franciscopuga.es.
