"""Access to a site: a URL fetched only as its ``robots.txt`` allows, after its ``Crawl-delay``.

Pages and a crawl's sitemaps are fetched so; ``robots.txt`` itself and images
are not.
"""

from webharvest.diagnostics import Diagnostic
from webharvest.fetch import FetchError, Response
from webharvest.polite import PoliteFetcher
from webharvest.robots import Robots


class DisallowedError(Exception):
    """The site's ``robots.txt`` forbids the URL; ``refusal`` says how."""

    def __init__(self, refusal: Diagnostic) -> None:
        super().__init__(refusal.detail)
        self.refusal = refusal


class RobotsUnreadError(FetchError):
    """The site's ``robots.txt`` could not be read: its rules are unknown, so the URL is not fetched."""


def fetch_allowed(url: str, fetcher: PoliteFetcher, robots: Robots) -> Response:
    """``url``'s response, fetched through ``fetcher`` once ``robots`` allows it.

    Waits for the site's ``Crawl-delay`` first. Raises ``DisallowedError`` when
    ``robots.txt`` forbids ``url``, ``RobotsUnreadError`` when it cannot be read,
    and ``FetchError`` when the fetch of ``url`` gets no response.
    """
    try:
        permission = robots.allows(url)
    except FetchError as unread:
        raise RobotsUnreadError(unread.diagnostic) from unread
    if permission.refusal is not None:
        raise DisallowedError(permission.refusal)
    fetcher.honour_crawl_delay(url, permission.crawl_delay)
    return fetcher.fetch(url)
