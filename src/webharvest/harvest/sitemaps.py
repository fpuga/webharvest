"""A crawl's sitemaps: the pages its host's sitemaps list (ticket 19, decision 4).

Sitemaps are not pages: they never enter the manifest, nor count towards
``--max-pages``, and one that cannot be read is an ``info`` log.
"""

import logging
from collections import deque
from collections.abc import Iterable
from http import HTTPStatus

from webharvest.crawl import CrawlScope
from webharvest.discover import SitemapError, SitemapUrls, sitemap_urls
from webharvest.fetch import FetchError, Response, url_problem
from webharvest.gate import challenge
from webharvest.harvest.access import DisallowedError, fetch_allowed
from webharvest.polite import PoliteFetcher
from webharvest.robots import Robots
from webharvest.url import normalise


logger = logging.getLogger(__name__)

MAX_SITEMAPS = 20
"""Sitemaps read per crawl at most: each one waits its host's turn like a page."""


def sitemap_pages(
    root: str, scope: CrawlScope, *, fetcher: PoliteFetcher, robots: Robots
) -> tuple[str, ...]:
    """The URLs the sitemaps of the host at ``root`` list, in their order.

    Its ``/sitemap.xml``, then the ``Sitemap:`` lines of its ``robots.txt``;
    from a sitemap index, only the children that may list pages in ``scope``
    (``CrawlScope.may_list``), after the sitemaps already queued. Each is
    fetched through ``fetcher`` as ``robots`` allows, ``MAX_SITEMAPS`` at most.
    """
    queue: deque[str] = deque()
    seen: set[str] = set()
    _queue_new((f"{root}sitemap.xml", *robots.sitemaps(root)), queue, seen)
    pages: list[str] = []
    read = 0
    while queue:
        if read == MAX_SITEMAPS:
            logger.info("%d sitemaps read; %d more not read", read, len(queue))
            break
        url = queue.popleft()
        read += 1
        listed = _read(url, fetcher, robots)
        if listed is None:
            continue
        pages.extend(listed.pages)
        children = (
            child
            for child in listed.sitemaps
            if not url_problem(child) and scope.may_list(child)
        )
        _queue_new(children, queue, seen)
    return tuple(pages)


def _queue_new(urls: Iterable[str], queue: deque[str], seen: set[str]) -> None:
    """Queue each of ``urls`` whose normalised URL no sitemap queued before had."""
    for url in urls:
        try:
            key = normalise(url)
        except ValueError:  # urlsplit refuses it: it is logged when it is not read
            key = url
        if key not in seen:
            seen.add(key)
            queue.append(url)


def _read(url: str, fetcher: PoliteFetcher, robots: Robots) -> SitemapUrls | None:
    """What the sitemap at ``url`` lists; ``None``, logged, when it cannot be read."""
    response = _fetched(url, fetcher, robots)
    if response is None:
        return None
    if blocked := challenge(response):
        logger.info("sitemap %s not read: challenge: %s", url, blocked.detail)
        return None
    if response.status >= HTTPStatus.BAD_REQUEST:
        logger.info("sitemap %s not read: HTTP %d", url, response.status)
        return None
    try:
        return sitemap_urls(response.body)
    except SitemapError as error:
        logger.info("sitemap %s not read: %s", url, error)
        return None


def _fetched(url: str, fetcher: PoliteFetcher, robots: Robots) -> Response | None:
    """The sitemap's response, if ``robots`` allows it; ``None``, logged, without one."""
    if problem := url_problem(url):
        logger.info("sitemap %s not read: %s", url, problem)
        return None
    try:
        return fetch_allowed(url, fetcher, robots)
    except DisallowedError as disallowed:
        logger.info("sitemap %s not read: %s", url, disallowed.refusal.detail)
        return None
    except FetchError as error:
        failure = error.diagnostic
        logger.info("sitemap %s not read: %s: %s", url, failure.code, failure.detail)
        return None
