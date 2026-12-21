"""The seam: ``harvest`` and its loop over the frontier.

``harvest`` writes the output directory itself and rewrites the manifest after
each page, so an interrupted run keeps what was done. In a crawl, each page
tells the frontier what it discovered, and once the seed is visited, the
sitemaps of the crawl scope's host add their pages. The seam is ADR 0001's.
"""

from dataclasses import replace
from functools import partial

from webharvest import __version__
from webharvest.crawl import CrawlFrontier, Frontier, QueuedUrl
from webharvest.fetch import Fetcher
from webharvest.harvest.archive import archived_page, falls_back
from webharvest.harvest.content import now, record
from webharvest.harvest.live import Harvest, Visit, live_page
from webharvest.harvest.request import HarvestRequest
from webharvest.harvest.sitemaps import sitemap_pages
from webharvest.manifest import Manifest, Outcome, RunInfo
from webharvest.output import OutputDir
from webharvest.polite import MIN_INTERVAL_S, Clock, PoliteFetcher
from webharvest.render import Renderer
from webharvest.robots import Robots
from webharvest.wayback import Wayback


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
    fetch; ``None`` means there is no browser. With ``request.crawl``, the
    URLs its pages and its host's sitemaps discover in the crawl scope are
    harvested too, up to ``max_pages``. Raises ``OutputDirError`` when
    the directory cannot be written, and before any fetch when it cannot be
    created or read, or is not empty.
    """
    polite = PoliteFetcher(fetcher, MIN_INTERVAL_S, clock)
    out = OutputDir(request.out_dir, download_images=request.download_images)
    wayback = Wayback.politely(fetcher, clock) if request.wayback else None
    robots = Robots(polite)
    frontier = _frontier(request, polite, robots)
    run = Harvest(polite, robots, renderer, request.render, out, wayback, frontier)
    info = RunInfo(
        webharvest_version=__version__, command=request.command, started_at=now()
    )
    manifest = Manifest(records=(), run=info)
    out.write_manifest(manifest)
    for queued in frontier:
        visit = _harvest_page(queued, run)
        manifest = replace(manifest, records=(*manifest.records, visit.record))
        out.write_manifest(manifest)
        frontier.visited(visit.record, fetched=visit.fetched, found=visit.found)
    return manifest


def _frontier(
    request: HarvestRequest, fetcher: PoliteFetcher, robots: Robots
) -> Frontier:
    """``page``'s frontier, or a crawl's, whose sitemaps go through ``fetcher``."""
    if request.crawl is None:
        return Frontier(request.urls)
    [seed] = request.urls
    sitemaps = partial(sitemap_pages, fetcher=fetcher, robots=robots)
    return CrawlFrontier(seed, request.crawl, sitemaps=sitemaps)


def _harvest_page(queued: QueuedUrl, run: Harvest) -> Visit:
    """The page from its site, or from the Wayback Machine when the site gives none.

    A URL the frontier skips is recorded unfetched. Nothing is discovered from
    a capture: only from the live page.
    """
    if queued.skip is not None:
        skipped = record(queued, None, Outcome.SKIPPED, (queued.skip,))
        return Visit(skipped, fetched=False)
    visit = live_page(queued, run)
    if run.wayback is None or not falls_back(visit.record):
        return visit
    archived = archived_page(queued, visit.record, run.wayback, run.out)
    return replace(visit, record=archived)
