"""The harvest: every page of a run fetched, gated, extracted and written (ADR 0001).

The CLI's one seam. ``harvest`` writes the output directory itself and rewrites
the manifest after each page, so an interrupted run keeps what was done.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from webharvest import __version__
from webharvest.convert import ConversionError
from webharvest.crawl import Frontier, QueuedUrl, url_problem
from webharvest.decode import decode
from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import parse
from webharvest.extract import DEFAULT_EXTRACTOR, Extraction
from webharvest.fetch import Fetcher, FetchError, Response
from webharvest.gate import gate
from webharvest.manifest import Outcome, PageRecord, RunInfo
from webharvest.output import Frontmatter, OutputDir


COMMAND = "page"
SKIPPING_CODES = {Code.UNSUPPORTED_CONTENT_TYPE}
"""Gate diagnostics that skip a page; every other one fails it."""


class InvalidRequestError(Exception):
    """The request cannot be harvested; the message says which part and why."""


@dataclass(frozen=True)
class HarvestRequest:
    """What to harvest and where: validated on construction, before any fetch."""

    urls: tuple[str, ...]
    out_dir: Path

    def __post_init__(self) -> None:
        if not self.urls:
            raise InvalidRequestError("no URL to harvest")
        for url in self.urls:
            if problem := url_problem(url):
                raise InvalidRequestError(f"invalid URL {url!r}: {problem}")


@dataclass(frozen=True)
class HarvestReport:
    """The manifest's content: one record per page, in the order they were visited."""

    records: tuple[PageRecord, ...]
    run: RunInfo
    manifest: Path


def harvest(
    request: HarvestRequest,
    *,
    fetcher: Fetcher,
    # Ticket 29 widens this to ``Renderer | None``; until then no page is rendered.
    renderer: None,
) -> HarvestReport:
    """Harvest ``request``'s URLs into its output directory.

    Raises ``OutputDirError`` when the directory cannot be written, before any
    fetch if it cannot be created.
    """
    del renderer
    out = OutputDir(request.out_dir)
    run = RunInfo(webharvest_version=__version__, command=COMMAND, started_at=_now())
    records: list[PageRecord] = []
    out.write_manifest(records, run)
    for queued in Frontier(request.urls):
        records.append(_harvest_page(queued, fetcher, out))
        out.write_manifest(records, run)
    return HarvestReport(tuple(records), run, out.manifest_path)


def _harvest_page(queued: QueuedUrl, fetcher: Fetcher, out: OutputDir) -> PageRecord:
    fetched_at = _now()
    try:
        response = fetcher.fetch(queued.url)
    except FetchError as error:
        return _record(queued, None, Outcome.FAILED, (error.diagnostic,))
    if blocked := gate(response):
        return _record(queued, response, _gated_outcome(blocked), blocked)
    extraction = _extract(response)
    diagnostics = extraction.diagnostics
    if any(diagnostic.code is Code.NO_CONTENT for diagnostic in diagnostics):
        return _record(queued, response, Outcome.FAILED, diagnostics)
    file = out.write_page(
        _frontmatter(queued, response, extraction, fetched_at), extraction.markdown
    )
    record = _record(queued, response, Outcome.HARVESTED, diagnostics)
    return replace(record, file=file)


def _gated_outcome(diagnostics: tuple[Diagnostic, ...]) -> Outcome:
    if all(diagnostic.code in SKIPPING_CODES for diagnostic in diagnostics):
        return Outcome.SKIPPED
    return Outcome.FAILED


def _extract(response: Response) -> Extraction:
    """The page's content, by the pipeline its media type calls for: HTML's today.

    A page the converter cannot convert has no content: ``no_content`` with the
    converter's reason.
    """
    html = decode(response.body, response.headers.get("content-type", ""))
    try:
        return DEFAULT_EXTRACTOR.extract(parse(html, response.final_url))
    except ConversionError as error:
        return Extraction(
            markdown="",
            extractor=DEFAULT_EXTRACTOR.converter.label,
            diagnostics=(Diagnostic(Code.NO_CONTENT, str(error)),),
        )


def _record(
    queued: QueuedUrl,
    response: Response | None,
    outcome: Outcome,
    diagnostics: tuple[Diagnostic, ...],
) -> PageRecord:
    """The page's record, without a file: only ``write_page`` gives one."""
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
    queued: QueuedUrl, response: Response, extraction: Extraction, fetched_at: datetime
) -> Frontmatter:
    return Frontmatter(
        url=queued.url,
        final_url=response.final_url,
        http_status=response.status,
        fetched_at=fetched_at,
        # Filled by the metadata reader (ticket 26).
        title=None,
        author=None,
        date_published=None,
        date_modified=None,
        language=None,
        extractor=extraction.extractor,
        diagnostics=tuple(diagnostic.code for diagnostic in extraction.diagnostics),
        webharvest_version=__version__,
    )


def _now() -> datetime:
    return datetime.now(UTC)
