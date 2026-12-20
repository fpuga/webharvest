"""A page's content: what a harvest makes of a response, from the site or the archive.

A text page is kept as served; anything else is HTML, extracted by
``DEFAULT_EXTRACTOR``, whose main content also decides whether it is rendered. A page's record has a file only once ``Content.write``
wrote it.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime

from webharvest import __version__
from webharvest.convert import ConversionError
from webharvest.crawl import QueuedUrl
from webharvest.decode import decode
from webharvest.diagnostics import Code, Diagnostic, find
from webharvest.discover import DiscoveredUrl
from webharvest.dom import Dom, parse
from webharvest.escalation import render_reason
from webharvest.extract import DEFAULT_EXTRACTOR, Extraction
from webharvest.fetch import Response
from webharvest.frontmatter import Frontmatter
from webharvest.images import ImageSink
from webharvest.manifest import Outcome, PageRecord
from webharvest.media_type import is_text_page
from webharvest.metadata import Metadata
from webharvest.output import PageFiles
from webharvest.passthrough import passthrough
from webharvest.render import RenderMode


SKIPPING_CODES = frozenset({Code.UNSUPPORTED_CONTENT_TYPE})
"""Gate diagnostics that skip a page; every other one fails it."""


@dataclass(frozen=True)
class Content:
    """A page extracted, not written yet."""

    response: Response
    """The response it was extracted from."""
    files: PageFiles
    extraction: Extraction
    diagnostics: tuple[Diagnostic, ...]
    """The page's: what became of its render, if anything, then the extraction's."""
    found: tuple[DiscoveredUrl, ...] = ()
    """What a crawl discovered in the page, before it was extracted."""

    @property
    def no_content(self) -> Diagnostic | None:
        """The ``no_content`` diagnostic of a page with nothing to write, else ``None``."""
        return find(self.diagnostics, Code.NO_CONTENT)

    def discard_if_empty(self) -> Diagnostic | None:
        """Discard the files of a page with nothing to write; return its ``no_content``."""
        if empty := self.no_content:
            self.files.discard()
        return empty

    def frontmatter(self, record: PageRecord, fetched_at: datetime) -> Frontmatter:
        """The frontmatter of the page's file, for ``record``."""
        return Frontmatter(
            page=record,
            fetched_at=fetched_at,
            metadata=self.extraction.metadata,
            extractor=self.extraction.extractor,
            webharvest_version=__version__,
        )

    def write(self, frontmatter: Frontmatter) -> PageRecord:
        """Write the page's file; return ``frontmatter``'s record with the file."""
        file = self.files.write(frontmatter, self.extraction.markdown)
        return replace(frontmatter.page, file=file)


def kept_as_served(response: Response) -> Extraction | None:
    """A text page's content, kept as served: no Dom, no image and no render.

    ``None`` for any other page, which is HTML.
    """
    if not is_text_page(response.media_type):
        return None
    return passthrough(_text(response), response.media_type)


def parse_html(response: Response) -> Dom:
    """The ``Dom`` of an HTML response, decoded as a browser would."""
    return parse(_text(response), response.final_url)


def render_due(dom: Dom, mode: RenderMode) -> str | None:
    """Why the HTML page in ``dom`` is rendered under ``mode``; ``None`` when it is not.

    ``escalation.render_reason``, judged by ``DEFAULT_EXTRACTOR``'s main content.
    """
    return render_reason(dom, mode, DEFAULT_EXTRACTOR.main_content)


def extract_html(dom: Dom, images: ImageSink) -> Extraction:
    """The page's content as ``DEFAULT_EXTRACTOR`` extracts it.

    A page the converter cannot convert has no content: ``no_content`` with
    the converter's reason.
    """
    try:
        return DEFAULT_EXTRACTOR.extract(dom, images=images)
    except ConversionError as error:
        return Extraction(
            markdown="",
            metadata=Metadata(),
            extractor=DEFAULT_EXTRACTOR.converter.label,
            diagnostics=(Diagnostic(Code.NO_CONTENT, str(error)),),
        )


def gated_outcome(diagnostics: tuple[Diagnostic, ...]) -> Outcome:
    """``skipped`` when every diagnostic skips a page, else ``failed``."""
    if all(diagnostic.code in SKIPPING_CODES for diagnostic in diagnostics):
        return Outcome.SKIPPED
    return Outcome.FAILED


def record(
    queued: QueuedUrl,
    response: Response | None,
    outcome: Outcome,
    diagnostics: tuple[Diagnostic, ...],
) -> PageRecord:
    """The page's record, without a file: only ``Content.write`` gives one."""
    return PageRecord(
        url=queued.url,
        final_url=response.final_url if response else None,
        origin=queued.origin,
        outcome=outcome,
        http_status=response.status if response else None,
        file=None,
        diagnostics=diagnostics,
    )


def now() -> datetime:
    return datetime.now(UTC)


def _text(response: Response) -> str:
    return decode(response.body, response.headers.get("content-type", ""))
