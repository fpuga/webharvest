# webharvest

Harvest web pages and documentation trees as faithful Markdown for LLM agents, without silent content loss, and say _why_ a page could not be harvested: HTTP status, DNS error, WAF or challenge page, JS-rendered content, or detected extraction loss.

> [!WARNING]
> **A prototype, unstable.** webharvest grew out of the needs of the LLM-wiki pattern (agents that build and keep a Markdown wiki from web sources), and those needs are still being explored. Until they are, anything may change between versions without deprecation: the command-line interface, the output format, the exit codes, the scope of the tool and even its name. It is not on PyPI.
>
> It is public so that its author's own agents can install it; no one else is known to use it. Its feedback comes mostly from those agents' notes in their repositories; if you use it too, [issues are welcome](#the-agent-skill).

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

### The agent skill

If an agent will run webharvest, install its [skill](skills/webharvest/SKILL.md) too. It tells the agent when to harvest, what to check in the result and what to do with each diagnostic. The commands above do not install it:

```bash
mkdir -p ~/.agents/skills/webharvest
curl -fsSL https://raw.githubusercontent.com/fpuga/webharvest/main/skills/webharvest/SKILL.md -o ~/.agents/skills/webharvest/SKILL.md
```

Claude Code reads `~/.claude/skills/` instead: link the folder there, unless that folder already points to `~/.agents/skills/`.

**The skill writes down webharvest's faults.** When webharvest gets something wrong, the agent adds a note titled `webharvest: …` to the friction log of the repository it works in (`meta/friction-log.md`, or the one its `AGENTS.md` names), or to its final report if there is none. It sends nothing anywhere. If you use webharvest, you can open a [GitHub issue](https://github.com/fpuga/webharvest/issues) with the problems it notes; take out anything private first.

## Usage

```bash
webharvest page https://example.com/docs/intro --out-dir harvest
webharvest crawl https://example.com/docs/ --out-dir harvest
```

`webharvest --help` and each command's `--help` are the reference for flags, environment variables, configuration precedence and exit codes; `webharvest help <topic>` explains how to read a result.

## Output

One Markdown file per page with a YAML frontmatter, a folder next to it for the images it saves (`data:` images always, web images with `--download-images`), and a `manifest.json` that says page by page what was obtained and what may be missing. `webharvest help` lists the topics that describe them.

## Using it from an agent

Tell the agent the command exists and that `webharvest --help` explains it, pointing to each command's `--help` and to `webharvest help <topic>`. [The agent skill](#the-agent-skill) adds the judgment.

## Design decisions

- **Explicit diagnostics.** A page that cannot be harvested is reported with its cause, never as empty output.
- **The extraction strategy comes from a benchmark** over a corpus of real problematic pages ([`corpus/`](corpus/README.md)), not from taste.
- **No challenge or captcha evasion.** A normal browser User-Agent, `robots.txt` respected, a per-host rate limit.
- **No configuration file.** Flags and `WEBHARVEST_*` environment variables, with the precedence flag > environment variable > default.
- **Logs are not diagnostics.** Per-page diagnostics are part of the output; logs on stderr are not.

## Development

```bash
./scripts/install.sh   # set up the virtualenv, node tools, pre-commit hooks and the skill links
./scripts/test.sh      # tests with coverage (--network for the live-internet tier)
./scripts/lint.sh      # lint and type check changed files (--all for everything)
./scripts/format.sh    # format changed files (--all for everything)
```

`install.sh` links both skills of `skills/` into `~/.agents/skills/`: `webharvest`, and [`webharvest-intake`](skills/webharvest-intake/SKILL.md), which is only for maintaining webharvest. Run from a repository that uses webharvest, it brings the notes its agents left there into this clone's `.scratch/`.

To run webharvest from your other repositories while you develop it, install the CLI from the clone too, since `install.sh` does not:

```bash
uv tool install --editable .               # on PATH, running the clone's code
uv tool install --editable --reinstall .   # again, when the dependencies change
```

The command and the linked skills then follow your working copy, uncommitted changes included, so they always match each other. Skip the `curl` of [the agent skill](#the-agent-skill): it would write through the link into the clone.

Contributor guides live in [`docs/contributors/`](docs/contributors/); agents start at [`AGENTS.md`](AGENTS.md).

## Why not…

- **trafilatura alone?** It drops lists, icon-only table cells and trailing sections without saying so, and its caller cannot tell an HTTP 403 from an empty page. See the [extractor landscape](.scratch/harvester-v2/research/02-extractor-landscape.md).
- **A remote extraction service (Jina Reader, Firecrawl)?** They are used only as a ceiling in the benchmark, never in the CLI.

## License

[Apache-2.0](LICENSE), with the attribution notices in [`NOTICE`](NOTICE).

Text quoted from third-party pages is not covered by this license: the hand-reduced HTML fixtures in [`tests/fixtures/`](tests/fixtures/README.md) and the expected strings in [`corpus/manifest.yaml`](corpus/README.md), which the benchmark results in `bench/` repeat. That text remains its owners', and is kept as short excerpts only to reproduce extraction failures. To have an excerpt removed, write to correo@franciscopuga.es.
