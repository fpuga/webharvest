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
from webharvest.dates import timestamp
from webharvest.decode import decode
from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import Dom, parse
from webharvest.escalation import UnusableRenderError, render_page, render_reason
from webharvest.extract import DEFAULT_EXTRACTOR, Extraction
from webharvest.fetch import Fetcher, FetchError, Response, url_problem
from webharvest.frontmatter import Frontmatter
from webharvest.gate import gate
from webharvest.images import ImageSink
from webharvest.manifest import Manifest, Outcome, PageRecord, RunInfo
from webharvest.media_type import is_text_page
from webharvest.metadata import Metadata
from webharvest.output import OutputDir, PageFiles
from webharvest.passthrough import passthrough
from webharvest.polite import MIN_INTERVAL_S, Clock, PoliteFetcher
from webharvest.render import Renderer, RenderMode
from webharvest.robots import Robots
from webharvest.wayback import Wayback, WaybackUnavailableError


COMMAND = "page"
SKIPPING_CODES = frozenset({Code.UNSUPPORTED_CONTENT_TYPE})
"""Gate diagnostics that skip a page; every other one fails it."""


@dataclass(frozen=True)
class _Harvest:
    """What every page of a harvest shares.

    It reaches the sites politely, as their ``robots.txt`` allows, and through
    a browser when a page needs one and there is one; it writes into ``out``.
    """

    fetcher: PoliteFetcher
    robots: Robots
    renderer: Renderer | None
    render: RenderMode
    out: OutputDir
    wayback: Wayback | None
    """Where a page that fails, or that ``robots.txt`` forbids, is looked for."""

    def page_files(self, url: str) -> PageFiles:
        """The files of a page from its site: its images take their hosts' turns."""
        return self.out.page_files(url, downloader=self.fetcher)


@dataclass(frozen=True)
class _Html:
    """An HTML page to extract: its static response and DOM, or its render's."""

    response: Response
    """The response the page's record describes."""
    dom: Dom
    diagnostics: tuple[Diagnostic, ...] = ()
    """What became of its render, which the extraction's diagnostics follow."""


@dataclass(frozen=True)
class _Content:
    """A page extracted, not written yet."""

    response: Response
    """The response it was extracted from."""
    files: PageFiles
    extraction: Extraction
    diagnostics: tuple[Diagnostic, ...]
    """The page's: what became of its render, if anything, then the extraction's."""

    @property
    def no_content(self) -> Diagnostic | None:
        """The ``no_content`` diagnostic of a page with nothing to write, else ``None``."""
        return _find(self.diagnostics, Code.NO_CONTENT)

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


def harvest(
    request: HarvestRequest,
    *,
    fetcher: Fetcher,
    renderer: Renderer | None,
    clock: Clock,
) -> Manifest:
    """Harvest ``request``'s URLs into its output directory; return its manifest.

    Every request, ``robots.txt`` and images included, goes through one
    ``PoliteFetcher`` over ``fetcher``, which waits on ``clock``, and a page
    its site's ``robots.txt`` disallows is skipped unfetched. An HTML page is
    rendered by ``renderer`` as ``request.render`` says, after its static
    fetch; ``None`` means there is no browser. Raises ``OutputDirError`` when
    the directory cannot be written, before any fetch if it cannot be created.
    """
    polite = PoliteFetcher(fetcher, MIN_INTERVAL_S, clock)
    out = OutputDir(request.out_dir, download_images=request.download_images)
    wayback = Wayback.politely(fetcher, clock) if request.wayback else None
    run = _Harvest(polite, Robots(polite), renderer, request.render, out, wayback)
    info = RunInfo(webharvest_version=__version__, command=COMMAND, started_at=_now())
    manifest = Manifest(records=(), run=info)
    out.write_manifest(manifest)
    for queued in Frontier(request.urls):
        page = _harvest_page(queued, run)
        manifest = replace(manifest, records=(*manifest.records, page))
        out.write_manifest(manifest)
    return manifest


def _harvest_page(queued: QueuedUrl, run: _Harvest) -> PageRecord:
    """The page from its site, or from the Wayback Machine when the site gives none."""
    record = _live_page(queued, run)
    if run.wayback is None or not _falls_back(record):
        return record
    return _archived_page(queued, record, run.wayback, run.out)


def _live_page(queued: QueuedUrl, run: _Harvest) -> PageRecord:
    fetched_at = _now()
    try:
        permission = run.robots.allows(queued.url)
        if permission.refusal is not None:
            return _record(queued, None, Outcome.SKIPPED, (permission.refusal,))
        run.fetcher.honour_crawl_delay(queued.url, permission.crawl_delay)
        response = run.fetcher.fetch(queued.url)
    except FetchError as error:
        return _record(queued, None, Outcome.FAILED, (error.diagnostic,))
    if blocked := gate(response):
        return _record(queued, response, _gated_outcome(blocked), blocked)
    if (kept := _kept_as_served(response)) is not None:
        files = run.page_files(response.final_url)
        content = _Content(response, files, kept, kept.diagnostics)
        return _written(queued, content, fetched_at)
    return _html_page(queued, _Html(response, _dom(response)), run, fetched_at)


def _html_page(
    queued: QueuedUrl, static: _Html, run: _Harvest, fetched_at: datetime
) -> PageRecord:
    """The page extracted from its static HTML, or from its render when one is due.

    When the render gives no page to extract, under ``auto`` the static HTML is
    extracted with the reason (``render_unavailable``, or ``render_error`` with
    the failure's code); with ``--render always`` the page fails.
    """
    reason = render_reason(static.dom, run.render, DEFAULT_EXTRACTOR.main_content)
    if reason is None:
        return _written(queued, _extracted(static, run), fetched_at)
    try:
        content = _rendered(queued.url, reason, run)
    except UnusableRenderError as unusable:
        if run.render.required:
            return _render_failed(queued, unusable)
        kept = replace(static, diagnostics=(unusable.static_kept(reason),))
        content = _extracted(kept, run)
    return _written(queued, content, fetched_at)


def _rendered(url: str, reason: str, run: _Harvest) -> _Content:
    """The page extracted from its render; raises ``UnusableRenderError`` without one.

    The render's navigation waits for its host's turn like any request. Under
    ``auto``, a render without content is unusable too: the static HTML may
    have some. With ``--render always`` it fails the page with ``no_content``.
    """
    if run.renderer is None:
        raise UnusableRenderError(
            Diagnostic(Code.RENDER_UNAVAILABLE, "no Chrome found")
        )
    run.fetcher.take_turn(url)
    page = render_page(url, run.renderer, reason)
    content = _extracted(_Html(page.response, page.dom, (page.diagnostic,)), run)
    if (empty := content.no_content) and not run.render.required:
        content.files.discard()
        raise UnusableRenderError(empty, page.response)
    return content


def _render_failed(queued: QueuedUrl, unusable: UnusableRenderError) -> PageRecord:
    """The record of a page whose render failed it, as a fetch failure would.

    It describes the rendered response when the render had one, else none.
    """
    diagnostics = (unusable.diagnostic,)
    return _record(queued, unusable.response, _gated_outcome(diagnostics), diagnostics)


def _extracted(page: _Html, run: _Harvest) -> _Content:
    # The page's images are saved while it is extracted, under its slug.
    files = run.page_files(page.response.final_url)
    extraction = _extract_html(page.dom, files.images)
    diagnostics = (*page.diagnostics, *extraction.diagnostics)
    return _Content(page.response, files, extraction, diagnostics)


def _written(queued: QueuedUrl, content: _Content, fetched_at: datetime) -> PageRecord:
    """The page written, or failed without content."""
    if content.discard_if_empty():
        return _record(queued, content.response, Outcome.FAILED, content.diagnostics)
    record = _record(queued, content.response, Outcome.HARVESTED, content.diagnostics)
    return content.write(content.frontmatter(record, fetched_at))


def _falls_back(record: PageRecord) -> bool:
    """Whether the Wayback Machine is asked for the page: failed, or robots forbid it."""
    return (
        record.outcome is Outcome.FAILED
        or _find(record.diagnostics, Code.ROBOTS_DISALLOWED) is not None
    )


def _archived_page(
    queued: QueuedUrl, live: PageRecord, wayback: Wayback, out: OutputDir
) -> PageRecord:
    """The page harvested from its latest capture, or failed without one.

    Its record keeps describing the live site: its URL, status and diagnostics,
    then ``wayback`` and the capture's extraction's, or ``wayback_unavailable``.
    A capture is never rendered.
    """
    fetched_at = _now()
    try:
        capture = wayback.capture(queued.url)
    except WaybackUnavailableError as unavailable:
        return _wayback_unavailable(live, unavailable.detail)
    # Named after the live site; its images take archive.org's turn too.
    files = out.page_files(live.final_url or queued.url, downloader=wayback.fetcher)
    extraction = _capture_extraction(capture.response, files.images)
    content = _Content(capture.response, files, extraction, extraction.diagnostics)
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
    kept = _kept_as_served(response)
    return kept if kept is not None else _extract_html(_dom(response), images)


def _kept_as_served(response: Response) -> Extraction | None:
    """A text page's content, kept as served: no Dom, no image and no render.

    ``None`` for any other page, which is HTML.
    """
    if not is_text_page(response.media_type):
        return None
    return passthrough(_text(response), response.media_type)


def _dom(response: Response) -> Dom:
    return parse(_text(response), response.final_url)


def _text(response: Response) -> str:
    return decode(response.body, response.headers.get("content-type", ""))


def _find(diagnostics: tuple[Diagnostic, ...], code: Code) -> Diagnostic | None:
    """The first diagnostic of ``code`` among ``diagnostics``, else ``None``."""
    return next((each for each in diagnostics if each.code is code), None)


def _wayback_unavailable(live: PageRecord, detail: str) -> PageRecord:
    unavailable = Diagnostic(Code.WAYBACK_UNAVAILABLE, detail)
    return replace(
        live, outcome=Outcome.FAILED, diagnostics=(*live.diagnostics, unavailable)
    )


def _gated_outcome(diagnostics: tuple[Diagnostic, ...]) -> Outcome:
    if all(diagnostic.code in SKIPPING_CODES for diagnostic in diagnostics):
        return Outcome.SKIPPED
    return Outcome.FAILED


def _extract_html(dom: Dom, images: ImageSink) -> Extraction:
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


def _now() -> datetime:
    return datetime.now(UTC)
