"""A page from its capture: harvested from the Wayback Machine when its site gives none.

A capture is extracted as a static page is, never rendered, and nothing is
discovered from it: its record keeps describing the live site.
"""

from dataclasses import replace

from webharvest.crawl import QueuedUrl
from webharvest.dates import timestamp
from webharvest.diagnostics import Code, Diagnostic, find
from webharvest.extract import Extraction
from webharvest.fetch import Response
from webharvest.harvest.content import (
    Content,
    extract_html,
    kept_as_served,
    now,
    parse_html,
)
from webharvest.images import ImageSink
from webharvest.manifest import Outcome, PageRecord
from webharvest.output import OutputDir
from webharvest.wayback import Wayback, WaybackUnavailableError


def falls_back(record: PageRecord) -> bool:
    """Whether the Wayback Machine is asked for the page: failed, or robots forbid it."""
    return (
        record.outcome is Outcome.FAILED
        or find(record.diagnostics, Code.ROBOTS_DISALLOWED) is not None
    )


def archived_page(
    queued: QueuedUrl, live: PageRecord, wayback: Wayback, out: OutputDir
) -> PageRecord:
    """The page harvested from its latest capture, or failed without one.

    Its record keeps describing the live site: its URL, status and diagnostics,
    then ``wayback`` and the capture's extraction's, or ``wayback_unavailable``.
    A capture is never rendered.
    """
    fetched_at = now()
    try:
        capture = wayback.capture(queued.url)
    except WaybackUnavailableError as unavailable:
        return _wayback_unavailable(live, unavailable.detail)
    # Named after the live site; its images take archive.org's turn too.
    files = out.page_files(live.final_url or queued.url, downloader=wayback.fetcher)
    extraction = _capture_extraction(capture.response, files.images)
    content = Content(capture.response, files, extraction, extraction.diagnostics)
    if empty := content.discard_if_empty():
        return _wayback_unavailable(
            live, f"capture {capture.wayback_url}: {empty.code}: {empty.detail}"
        )
    archived = Diagnostic(
        Code.WAYBACK,
        f"captured {timestamp(capture.captured_at)}, {capture.wayback_url}",
    )
    record = replace(
        live,
        outcome=Outcome.HARVESTED,
        diagnostics=(*live.diagnostics, archived, *content.diagnostics),
    )
    frontmatter = replace(
        content.frontmatter(record, fetched_at),
        wayback_url=capture.wayback_url,
        captured_at=capture.captured_at,
    )
    return content.write(frontmatter)


def _capture_extraction(response: Response, images: ImageSink) -> Extraction:
    """The content of a capture: a text page kept as served, else HTML extracted."""
    kept = kept_as_served(response)
    return kept if kept is not None else extract_html(parse_html(response), images)


def _wayback_unavailable(live: PageRecord, detail: str) -> PageRecord:
    unavailable = Diagnostic(Code.WAYBACK_UNAVAILABLE, detail)
    return replace(
        live, outcome=Outcome.FAILED, diagnostics=(*live.diagnostics, unavailable)
    )
