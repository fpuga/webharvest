"""What the tests of the harvest seam share: a harvest on fakes, and how to read its output."""

import json
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urljoin

import yaml

from tests.fakes import NOT_FOUND, FakeClock, FakeFetcher, FakeRenderer
from tests.helpers import html_response
from webharvest.crawl import Crawl
from webharvest.harvest import HarvestRequest, harvest
from webharvest.manifest import Manifest
from webharvest.render import RenderMode


ROOT = "https://example.com/"
URL = "https://example.com/docs/intro"
ROBOTS = "https://example.com/robots.txt"
FILE = "example.com-docs-intro.md"
PAGE = (
    "<html><body><nav>Menu</nav><main><h1>Intro</h1><p>Hello.</p></main></body></html>"
)
WEBHARVEST = version("webharvest")


def run(  # noqa: PLR0913 - a keyword per option of the request, plus the adapters
    fetcher: FakeFetcher,
    out_dir: Path,
    *urls: str,
    download_images: bool = False,
    clock: FakeClock | None = None,
    renderer: FakeRenderer | None = None,
    render: RenderMode = RenderMode.NEVER,
    wayback: bool = False,
    crawl: Crawl | None = None,
) -> Manifest:
    """Harvest ``urls`` (``URL`` by default) on sites without ``robots.txt``.

    Unless the test programmed one, each site's ``robots.txt`` answers 404.
    No page is rendered unless ``render`` says: the short pages of these tests
    would fire an escalation signal. Without ``renderer``, there is no Chrome.
    """
    urls = urls or (URL,)
    for url in urls:
        robots = urljoin(url, "/robots.txt")
        if robots not in fetcher.answers and robots not in fetcher.in_turn:
            fetcher.respond(html_response(robots, NOT_FOUND, status=404))
    clock = clock or FakeClock()
    return harvest(
        HarvestRequest(
            urls=urls,
            out_dir=out_dir,
            download_images=download_images,
            render=render,
            wayback=wayback,
            crawl=crawl,
        ),
        fetcher=fetcher,
        renderer=renderer,
        clock=clock.clock,
    )


def manifest(out_dir: Path) -> dict:
    return json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))


def pages(out_dir: Path) -> list[dict]:
    return manifest(out_dir)["pages"]


def frontmatter(path: Path) -> dict:
    _, block, _ = path.read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(block)


def markdown_files(out_dir: Path) -> list[str]:
    return sorted(path.name for path in out_dir.glob("*.md"))


def body(out_dir: Path, file: str = FILE) -> str:
    return (out_dir / file).read_text(encoding="utf-8").split("---\n", 2)[2]


PNG = b"\x89PNG\r\n\x1a\n"


DIAGRAM = "https://example.com/i/diagram.png"


def page_with_images(*images: str) -> str:
    return f"<html><body><main><p>Text.</p>{''.join(images)}</main></body></html>"


SHELL = "<html><body><div id='app'></div></body></html>"
"""A single-page application before its scripts ran: two escalation signals fire."""


EMPTY = "<html><body><main></main></body></html>"
"""A render whose DOM has no content."""


AUTO = RenderMode.AUTO
