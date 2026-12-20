"""What a harvest is asked to do, validated before any I/O."""

from dataclasses import dataclass
from pathlib import Path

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

    def __post_init__(self) -> None:
        if not self.urls:
            raise InvalidRequestError("no URL to harvest")
        for url in self.urls:
            if problem := url_problem(url):
                raise InvalidRequestError(f"invalid URL {url!r}: {problem}")
