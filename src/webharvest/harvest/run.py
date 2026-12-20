"""The seam: ``harvest`` and its loop over the frontier (ADR 0001).

``harvest`` writes the output directory itself and rewrites the manifest after
each page, so an interrupted run keeps what was done.
"""

from dataclasses import replace

from webharvest import __version__
from webharvest.crawl import Frontier, QueuedUrl
from webharvest.fetch import Fetcher
from webharvest.harvest.archive import archived_page, falls_back
from webharvest.harvest.content import now
from webharvest.harvest.live import Harvest, live_page
from webharvest.harvest.request import HarvestRequest
from webharvest.manifest import Manifest, PageRecord, RunInfo
from webharvest.output import OutputDir
from webharvest.polite import MIN_INTERVAL_S, Clock, PoliteFetcher
from webharvest.render import Renderer
from webharvest.robots import Robots
from webharvest.wayback import Wayback


COMMAND = "page"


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
    run = Harvest(polite, Robots(polite), renderer, request.render, out, wayback)
    info = RunInfo(webharvest_version=__version__, command=COMMAND, started_at=now())
    manifest = Manifest(records=(), run=info)
    out.write_manifest(manifest)
    for queued in Frontier(request.urls):
        page = _harvest_page(queued, run)
        manifest = replace(manifest, records=(*manifest.records, page))
        out.write_manifest(manifest)
    return manifest


def _harvest_page(queued: QueuedUrl, run: Harvest) -> PageRecord:
    """The page from its site, or from the Wayback Machine when the site gives none."""
    record = live_page(queued, run)
    if run.wayback is None or not falls_back(record):
        return record
    return archived_page(queued, record, run.wayback, run.out)
