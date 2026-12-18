"""The harvest: every page of a run fetched, gated, extracted and written (ADR 0001).

The CLI's one seam. ``harvest`` writes the output directory itself and rewrites
the manifest after each page, so an interrupted run keeps what was done.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from webharvest import __version__
from webharvest.convert import ConversionError
from webharvest.crawl import Frontier, QueuedUrl
from webharvest.decode import decode
from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import parse
from webharvest.extract import DEFAULT_EXTRACTOR, Extraction
from webharvest.fetch import Fetcher, FetchError, Response, url_problem
from webharvest.frontmatter import Frontmatter
from webharvest.gate import gate
from webharvest.images import ImageSink
from webharvest.manifest import Manifest, Outcome, PageRecord, RunInfo
from webharvest.media_type import is_text_page
from webharvest.metadata import Metadata
from webharvest.output import OutputDir
from webharvest.passthrough import passthrough
from webharvest.polite import MIN_INTERVAL_S, Clock, PoliteFetcher
from webharvest.robots import Robots


COMMAND = "page"
SKIPPING_CODES = frozenset({Code.UNSUPPORTED_CONTENT_TYPE})
"""Gate diagnostics that skip a page; every other one fails it."""


@dataclass(frozen=True)
class _Access:
    """How a harvest reaches the sites: politely, and as their ``robots.txt`` allows."""

    fetcher: PoliteFetcher
    robots: Robots


class InvalidRequestError(Exception):
    """The request cannot be harvested; the message says which part and why."""


@dataclass(frozen=True)
class HarvestRequest:
    """What to harvest and where: validated on construction, before any fetch."""

    urls: tuple[str, ...]
    out_dir: Path
    download_images: bool = False
    """Download the web images of each page; its ``data:`` images are always saved."""

    def __post_init__(self) -> None:
        if not self.urls:
            raise InvalidRequestError("no URL to harvest")
        for url in self.urls:
            if problem := url_problem(url):
                raise InvalidRequestError(f"invalid URL {url!r}: {problem}")


def harvest(
    request: HarvestRequest,
    *,
    fetcher: Fetcher,
    # Ticket 29 widens this to ``Renderer | None``; until then no page is rendered.
    renderer: None,
    clock: Clock,
) -> Manifest:
    """Harvest ``request``'s URLs into its output directory; return its manifest.

    Every request, ``robots.txt`` and images included, goes through one
    ``PoliteFetcher`` over ``fetcher``, which waits on ``clock``, and a page
    its site's ``robots.txt`` disallows is skipped unfetched. Raises
    ``OutputDirError`` when the directory cannot be written, before any fetch
    if it cannot be created.
    """
    del renderer
    polite = PoliteFetcher(fetcher, MIN_INTERVAL_S, clock.sleep, clock.monotonic)
    access = _Access(polite, Robots(polite))
    out = OutputDir(
        request.out_dir, downloader=polite if request.download_images else None
    )
    run = RunInfo(webharvest_version=__version__, command=COMMAND, started_at=_now())
    manifest = Manifest(records=(), run=run)
    out.write_manifest(manifest)
    for queued in Frontier(request.urls):
        page = _harvest_page(queued, access, out)
        manifest = replace(manifest, records=(*manifest.records, page))
        out.write_manifest(manifest)
    return manifest


def _harvest_page(queued: QueuedUrl, access: _Access, out: OutputDir) -> PageRecord:
    fetched_at = _now()
    try:
        permission = access.robots.allows(queued.url)
        if permission.refusal is not None:
            return _record(queued, None, Outcome.SKIPPED, (permission.refusal,))
        access.fetcher.honour_crawl_delay(queued.url, permission.crawl_delay)
        response = access.fetcher.fetch(queued.url)
    except FetchError as error:
        return _record(queued, None, Outcome.FAILED, (error.diagnostic,))
    if blocked := gate(response):
        return _record(queued, response, _gated_outcome(blocked), blocked)
    # The page's images are saved while it is extracted, under its slug.
    files = out.page_files(response.final_url)
    extraction = _extract(response, files.images)
    diagnostics = extraction.diagnostics
    if any(diagnostic.code is Code.NO_CONTENT for diagnostic in diagnostics):
        files.discard()
        return _record(queued, response, Outcome.FAILED, diagnostics)
    record = _record(queued, response, Outcome.HARVESTED, diagnostics)
    file = files.write(
        _frontmatter(record, extraction, fetched_at), extraction.markdown
    )
    return replace(record, file=file)


def _gated_outcome(diagnostics: tuple[Diagnostic, ...]) -> Outcome:
    if all(diagnostic.code in SKIPPING_CODES for diagnostic in diagnostics):
        return Outcome.SKIPPED
    return Outcome.FAILED


def _extract(response: Response, images: ImageSink) -> Extraction:
    """The page's content, by the path its media type calls for.

    A text page is kept as served: no ``Dom``, no image, no render. Anything
    else the gate let through is HTML, extracted by ``DEFAULT_EXTRACTOR``; a
    page the converter cannot convert has no content: ``no_content`` with the
    converter's reason.
    """
    text = decode(response.body, response.headers.get("content-type", ""))
    if is_text_page(response.media_type):
        return passthrough(text, response.media_type)
    try:
        return DEFAULT_EXTRACTOR.extract(parse(text, response.final_url), images=images)
    except ConversionError as error:
        return Extraction(
            markdown="",
            metadata=Metadata(),
            extractor=DEFAULT_EXTRACTOR.converter.label,
            diagnostics=(Diagnostic(Code.NO_CONTENT, str(error)),),
        )


def _record(
    queued: QueuedUrl,
    response: Response | None,
    outcome: Outcome,
    diagnostics: tuple[Diagnostic, ...],
) -> PageRecord:
    """The page's record, without a file: only ``PageFiles.write`` gives one."""
    return PageRecord(
        url=queued.url,
        final_url=response.final_url if response else None,
        origin=queued.origin,
        outcome=outcome,
        http_status=response.status if response else None,
        file=None,
        diagnostics=diagnostics,
    )


def _frontmatter(
    record: PageRecord, extraction: Extraction, fetched_at: datetime
) -> Frontmatter:
    return Frontmatter(
        page=record,
        fetched_at=fetched_at,
        metadata=extraction.metadata,
        extractor=extraction.extractor,
        webharvest_version=__version__,
    )


def _now() -> datetime:
    return datetime.now(UTC)
