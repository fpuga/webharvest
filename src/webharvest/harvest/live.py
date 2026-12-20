"""A page from its site: fetched as ``robots.txt`` allows, gated, rendered when due.

A text page is kept as served; an HTML page is extracted from its static HTML,
or from its render when one is due (``escalation.render_reason``). In a crawl,
the URLs an HTML page links to are discovered from the ``Dom`` that is
extracted, before the pre-pass changes it; a text page is a leaf.
"""

from dataclasses import dataclass, replace
from datetime import datetime

from webharvest.crawl import Frontier, QueuedUrl
from webharvest.diagnostics import Code, Diagnostic
from webharvest.discover import DiscoveredUrl, links
from webharvest.dom import Dom
from webharvest.escalation import UnusableRenderError, render_page
from webharvest.fetch import FetchError, Response
from webharvest.gate import gate
from webharvest.harvest.access import DisallowedError, RobotsUnreadError, fetch_allowed
from webharvest.harvest.content import (
    Content,
    extract_html,
    gated_outcome,
    kept_as_served,
    now,
    parse_html,
    record,
    render_due,
)
from webharvest.manifest import Outcome, PageRecord
from webharvest.output import OutputDir, PageFiles
from webharvest.polite import PoliteFetcher
from webharvest.render import Renderer, RenderMode
from webharvest.robots import Robots
from webharvest.wayback import Wayback


@dataclass(frozen=True)
class Harvest:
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
    frontier: Frontier
    """The URLs to visit: whether the harvest discovers, and what it harvested."""

    def page_files(self, url: str) -> PageFiles:
        """The files of a page from its site: its images take their hosts' turns."""
        return self.out.page_files(url, downloader=self.fetcher)


@dataclass(frozen=True)
class Visit:
    """What became of a page from its site, for the manifest and the frontier."""

    record: PageRecord
    fetched: bool = True
    """Whether the page was fetched, which counts towards a crawl's ``max_pages``."""
    found: tuple[DiscoveredUrl, ...] = ()
    """What a crawl discovered in it."""


@dataclass(frozen=True)
class _Html:
    """An HTML page to extract: its static response and DOM, or its render's."""

    response: Response
    """The response the page's record describes."""
    dom: Dom
    diagnostics: tuple[Diagnostic, ...] = ()
    """What became of its render, which the extraction's diagnostics follow."""


def live_page(queued: QueuedUrl, run: Harvest) -> Visit:
    """The page from its site, harvested, or why not.

    A discovered URL that ends where a page of the harvest was harvested is
    skipped as a ``duplicate``.
    """
    fetched_at = now()
    response = _fetched(queued, run)
    if isinstance(response, Visit):
        return response
    if duplicate := run.frontier.duplicate_of(queued, response.final_url):
        return Visit(record(queued, response, Outcome.SKIPPED, (duplicate,)))
    if blocked := gate(response):
        return Visit(record(queued, response, gated_outcome(blocked), blocked))
    if (kept := kept_as_served(response)) is not None:
        files = run.page_files(response.final_url)
        content = Content(response, files, kept, kept.diagnostics)
        return _written(queued, content, fetched_at)
    return _html_page(queued, _Html(response, parse_html(response)), run, fetched_at)


def _fetched(queued: QueuedUrl, run: Harvest) -> Response | Visit:
    """The page's response, or its visit without one.

    A page ``robots.txt`` forbids, or whose ``robots.txt`` cannot be read, is
    not fetched, which a crawl does not count.
    """
    try:
        return fetch_allowed(queued.url, run.fetcher, run.robots)
    except DisallowedError as disallowed:
        refused = record(queued, None, Outcome.SKIPPED, (disallowed.refusal,))
        return Visit(refused, fetched=False)
    except RobotsUnreadError as unread:
        failed = record(queued, None, Outcome.FAILED, (unread.diagnostic,))
        return Visit(failed, fetched=False)
    except FetchError as error:
        return Visit(record(queued, None, Outcome.FAILED, (error.diagnostic,)))


def _html_page(
    queued: QueuedUrl, static: _Html, run: Harvest, fetched_at: datetime
) -> Visit:
    """The page extracted from its static HTML, or from its render when one is due.

    When the render gives no page to extract, under ``auto`` the static HTML is
    extracted with the reason (``render_unavailable``, or ``render_error`` with
    the failure's code); with ``--render always`` the page fails.
    """
    reason = render_due(static.dom, run.render)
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


def _rendered(url: str, reason: str, run: Harvest) -> Content:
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


def _render_failed(queued: QueuedUrl, unusable: UnusableRenderError) -> Visit:
    """A page whose render failed it, recorded as a fetch failure would be.

    It describes the rendered response when the render had one, else none.
    """
    diagnostics = (unusable.diagnostic,)
    outcome = gated_outcome(diagnostics)
    return Visit(record(queued, unusable.response, outcome, diagnostics))


def _extracted(page: _Html, run: Harvest) -> Content:
    # Discovered before the extraction, whose pre-pass changes the tree.
    found = links(page.dom) if run.frontier.crawling else ()
    # The page's images are saved while it is extracted, under its slug.
    files = run.page_files(page.response.final_url)
    extraction = extract_html(page.dom, files.images)
    diagnostics = (*page.diagnostics, *extraction.diagnostics)
    return Content(page.response, files, extraction, diagnostics, found)


def _written(queued: QueuedUrl, content: Content, fetched_at: datetime) -> Visit:
    """The page written, or failed without content."""
    if content.discard_if_empty():
        failed = record(queued, content.response, Outcome.FAILED, content.diagnostics)
        return Visit(failed, found=content.found)
    harvested = record(queued, content.response, Outcome.HARVESTED, content.diagnostics)
    written = content.write(content.frontmatter(harvested, fetched_at))
    return Visit(written, found=content.found)
