"""``robots.txt``: whether a site lets webharvest fetch a URL, and its ``Crawl-delay``.

``Robots`` reads each site's ``robots.txt`` (RFC 9309) once, through the
``Fetcher`` it is given, and answers with ``urllib.robotparser``: its limits
are webharvest's (the first matching rule wins, not the longest; no ``*`` or
``$`` inside a path; a ``Crawl-delay`` in whole seconds only).
"""

from dataclasses import dataclass, replace
from http import HTTPStatus
from urllib.parse import urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import Fetcher, FetchError, Response
from webharvest.gate import challenge


AGENT = "webharvest"
"""The product token matched against ``User-agent`` lines; ``*`` groups apply too.

The requests themselves present a browser's user agent (``fetch.USER_AGENT``).
"""


@dataclass(frozen=True)
class Permission:
    """What a site's ``robots.txt`` says about one URL."""

    refusal: Diagnostic | None = None
    """The ``robots_disallowed`` diagnostic; ``None`` when the URL is allowed."""
    crawl_delay: float | None = None
    """The site's ``Crawl-delay`` for webharvest, in seconds; ``None`` without one."""

    @property
    def allowed(self) -> bool:
        return self.refusal is None


@dataclass(frozen=True)
class _Site:
    """A site's ``robots.txt`` as read: rules, or why everything is disallowed."""

    url: str
    parser: RobotFileParser
    refusal: Diagnostic | None = None


class Robots:
    """Each site's ``robots.txt``, fetched once and kept for the harvest."""

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher
        self._sites: dict[str, _Site | Diagnostic] = {}
        """Each site's ``robots.txt`` as read, or why it could not be read."""

    def allows(self, url: str) -> Permission:
        """Whether ``url`` may be fetched, and its site's ``Crawl-delay``.

        A client error (4xx) on ``robots.txt`` allows everything and a server
        error (5xx) disallows everything (RFC 9309 §2.3.1). A ``robots.txt``
        that could not be read, for a fetch without a response or a challenge
        (the gate's rule, whatever the status), raises a ``FetchError`` with
        that diagnostic, its detail prefixed ``robots.txt:``: the site's rules
        are unknown, so its pages are not fetched either.
        """
        site = self._site(_robots_url(url))
        if isinstance(site, Diagnostic):
            raise FetchError(site)
        delay = site.parser.crawl_delay(AGENT)
        crawl_delay = float(delay) if delay is not None else None
        if site.refusal is not None:
            return Permission(site.refusal, crawl_delay)
        if not site.parser.can_fetch(AGENT, url):
            refusal = Diagnostic(Code.ROBOTS_DISALLOWED, f"disallowed by {site.url}")
            return Permission(refusal, crawl_delay)
        return Permission(None, crawl_delay)

    def sitemaps(self, url: str) -> tuple[str, ...]:
        """The ``Sitemap:`` lines of the ``robots.txt`` that governs ``url``, in order.

        None when it could not be read.
        """
        site = self._site(_robots_url(url))
        if isinstance(site, Diagnostic):
            return ()
        return tuple(site.parser.site_maps() or ())

    def _site(self, robots_url: str) -> _Site | Diagnostic:
        if robots_url not in self._sites:
            self._sites[robots_url] = self._read(robots_url)
        return self._sites[robots_url]

    def _read(self, robots_url: str) -> _Site | Diagnostic:
        try:
            response = self._fetcher.fetch(robots_url)
        except FetchError as error:
            return _unread(error.diagnostic)
        if blocked := challenge(response):
            return _unread(blocked.after_retry(response.retried_after))
        parser = RobotFileParser(robots_url)
        if response.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
            parser.parse([])
            return _Site(robots_url, parser, _unreachable(robots_url, response))
        lines = (
            response.body.decode("utf-8-sig", errors="replace").splitlines()
            if response.status < HTTPStatus.BAD_REQUEST
            else []
        )
        parser.parse(lines)
        return _Site(robots_url, parser)


def _unread(failure: Diagnostic) -> Diagnostic:
    """Why the pages of a site whose ``robots.txt`` could not be read fail."""
    return replace(failure, detail=f"robots.txt: {failure.detail}")


def _unreachable(robots_url: str, response: Response) -> Diagnostic:
    refusal = Diagnostic(
        Code.ROBOTS_DISALLOWED,
        f"{robots_url} answered {response.status} {response.reason_phrase},"
        " which disallows the whole site until it answers",
    )
    return refusal.after_retry(response.retried_after)


def _robots_url(url: str) -> str:
    """The ``robots.txt`` that governs ``url``: same scheme, host and port."""
    parts = urlsplit(url)
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), "/robots.txt", "", "")
    )
