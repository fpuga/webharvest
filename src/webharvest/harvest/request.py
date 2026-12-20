"""The harvest request: what a harvest is asked to do, validated before any I/O."""

from dataclasses import dataclass
from pathlib import Path

from webharvest.crawl import Crawl
from webharvest.fetch import url_problem
from webharvest.render import RenderMode


class InvalidRequestError(Exception):
    """The request cannot be harvested; the message says which part and why."""


@dataclass(frozen=True)
class HarvestRequest:
    """What to harvest and where: validated on construction, before any fetch."""

    urls: tuple[str, ...]
    out_dir: Path
    download_images: bool = False
    """Download the web images of each page; its ``data:`` images are always saved."""
    render: RenderMode = RenderMode.AUTO
    """When an HTML page is rendered; a text page never is."""
    wayback: bool = False
    """Harvest the latest capture of a page that fails, or that robots.txt forbids."""
    crawl: Crawl | None = None
    """Crawl from the one URL, the seed; ``None`` harvests only the URLs given."""

    def __post_init__(self) -> None:
        if not self.urls:
            raise InvalidRequestError("no URL to harvest")
        for url in self.urls:
            if problem := url_problem(url):
                raise InvalidRequestError(f"invalid URL {url!r}: {problem}")
        if self.crawl is not None:
            _check_crawl(self.crawl, len(self.urls))

    @property
    def command(self) -> str:
        """The subcommand the request is for: ``page`` or ``crawl``."""
        return "page" if self.crawl is None else "crawl"


def _check_crawl(crawl: Crawl, seeds: int) -> None:
    if seeds != 1:
        raise InvalidRequestError(f"a crawl takes one URL, not {seeds}")
    if crawl.prefix is not None and (problem := url_problem(crawl.prefix)):
        raise InvalidRequestError(f"invalid --prefix {crawl.prefix!r}: {problem}")
    if crawl.max_pages < 1:
        raise InvalidRequestError(
            f"--max-pages must be 1 or more, not {crawl.max_pages}"
        )
