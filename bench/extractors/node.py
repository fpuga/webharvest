"""Node extractors: defuddle, Readability + turndown, mdream (``bench/node/``)."""

import json
from dataclasses import dataclass
from pathlib import Path

from bench.extractors._frontmatter import split_frontmatter
from bench.extractors._subprocess import read_json_object, run_tool
from bench.model import Extraction, ExtractorError, Page


NODE_DIR = Path(__file__).resolve().parents[1] / "node"
SCRIPT = NODE_DIR / "extract.mjs"
MDREAM = NODE_DIR / "node_modules" / ".bin" / "mdream"


def _package_version(package: str) -> str:
    manifest = NODE_DIR / "node_modules" / package / "package.json"
    try:
        return json.loads(manifest.read_text(encoding="utf-8"))["version"]
    except FileNotFoundError:
        raise ExtractorError(f"{package} not installed: run bench/install.sh") from None


@dataclass(frozen=True)
class NodeScript:
    """A tool run by ``bench/node/extract.mjs``, which prints JSON."""

    name: str
    tool: str
    family: str
    command: str

    def version(self) -> str:
        if self.tool == "defuddle":
            return _package_version("defuddle")
        packages = (
            "@mozilla/readability",
            "turndown",
            "@joplin/turndown-plugin-gfm",
            "jsdom",
        )
        return ", ".join(
            f"{package} {_package_version(package)}" for package in packages
        )

    def extract(self, page: Page) -> Extraction:
        return parse_output(
            run_tool(["node", SCRIPT, self.tool, page.url], page.html, cwd=NODE_DIR)
        )


def parse_output(stdout: str) -> Extraction:
    """Read the JSON ``extract.mjs`` prints."""
    output = read_json_object(stdout, ("markdown", "author", "published"))
    metadata = {
        "author": output["author"] or "",
        "date_published": output["published"] or "",
    }
    return Extraction(markdown=output["markdown"], metadata=metadata)


DEFUDDLE = NodeScript(
    name="defuddle",
    tool="defuddle",
    family="main-content",
    command="defuddle parse --markdown --json (Defuddle(linkedom document, final_url))",
)
READABILITY_TURNDOWN = NodeScript(
    name="readability-turndown",
    tool="readability-turndown",
    family="boundary+converter",
    command="Readability(JSDOM(html, final_url)).parse() → turndown + @joplin gfm (atx, fenced)",
)


@dataclass(frozen=True)
class Mdream:
    """mdream's light main-content mode."""

    name: str = "mdream-minimal"
    family: str = "full-page"
    command: str = "mdream --origin <final_url> --preset minimal"

    def version(self) -> str:
        return _package_version("mdream")

    def extract(self, page: Page) -> Extraction:
        markdown = run_tool(
            [MDREAM, "--origin", page.url, "--preset", "minimal"], page.html
        )
        _, body = split_frontmatter(markdown)
        return Extraction(markdown=body)
