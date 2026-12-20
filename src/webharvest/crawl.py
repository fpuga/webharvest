"""The frontier: the URLs a harvest visits, in order, each once, and a crawl's scope.

``page`` and ``crawl`` share one loop over a frontier (ADR 0001). ``page``'s
``Frontier`` holds the requested URLs as given, and discovers nothing. A
crawl's ``CrawlFrontier`` holds its seed, then what each page discovers inside
the crawl scope, breadth first, each URL normalised (``url.normalise``) and
visited once, up to its ``max_pages``.
"""

import mimetypes
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from typing import ClassVar
from urllib.parse import urlsplit

from webharvest.diagnostics import Code, Diagnostic
from webharvest.discover import DiscoveredUrl
from webharvest.fetch import url_problem
from webharvest.manifest import Origin, Outcome, PageRecord
from webharvest.media_type import HTML_MEDIA_TYPES, TEXT_MEDIA_TYPES
from webharvest.url import normalise


DEFAULT_MAX_PAGES = 40
MEDIA_TYPES = mimetypes.MimeTypes()
"""Python's own table of extensions, without the system's: the same types everywhere."""
FETCHED_TYPES = HTML_MEDIA_TYPES | TEXT_MEDIA_TYPES | {"application/x-httpd-php"}
"""Types guessed from a URL that are fetched: pages, and ``.php``, which serves them."""
RESOURCE_TYPES = frozenset({"text/css", "text/javascript", "application/wasm"})
RESOURCE_KINDS = frozenset({"image", "font"})
"""What a page loads rather than links to: neither fetched nor recorded."""

type SitemapReader = Callable[[str, CrawlScope], Iterable[str]]
"""The pages the sitemaps of a host list: given its root URL and the crawl scope."""


@dataclass(frozen=True)
class Crawl:
    """How far a crawl goes: its scope's prefix, if not the seed's, and its pages."""

    prefix: str | None = None
    """A URL whose crawl scope replaces the seed's; ``None`` for the seed's."""
    max_pages: int = DEFAULT_MAX_PAGES
    """How many URLs are fetched as pages, the seed included, whatever their outcome."""


@dataclass(frozen=True)
class QueuedUrl:
    url: str
    origin: Origin
    skip: Diagnostic | None = None
    """Why it is skipped without a fetch; ``None`` for a URL to visit."""


@dataclass(frozen=True)
class CrawlScope:
    """The part of a site a crawl may visit (``CONTEXT.md``): a host and a directory.

    Compared by whole path segments, on normalised URLs; the scheme does not count.
    """

    host: str
    """Lower case, with its port unless it is the scheme's default."""
    path: str
    """A directory: it ends with ``/``."""

    @classmethod
    def of(cls, url: str) -> CrawlScope:
        """The scope around ``url``: its directory, or itself when it has no extension.

        ``…/help/webframe.html`` → ``…/help/``; ``…/sdc`` → ``…/sdc/``.
        """
        parts = urlsplit(normalise(url))
        directory, _, last = parts.path.rpartition("/")
        if last and not PurePosixPath(last).suffix:
            directory = parts.path
        return cls(parts.netloc, f"{directory}/")

    def contains(self, url: str) -> bool:
        """Whether ``url`` is on the host, at the directory or below it."""
        path = self._path_on_host(url)
        return path is not None and (
            path == self.path[:-1] or path.startswith(self.path)
        )

    def may_list(self, sitemap: str) -> bool:
        """Whether a child sitemap may list pages in the scope.

        Its directory must contain the scope, or lie within it.
        """
        path = self._path_on_host(sitemap)
        if path is None:
            return False
        directory = path[: path.rfind("/") + 1]
        return self.path.startswith(directory) or directory.startswith(self.path)

    def _path_on_host(self, url: str) -> str | None:
        """``url``'s normalised path when it is on the scope's host, else ``None``."""
        parts = urlsplit(normalise(url))
        return parts.path if parts.netloc == self.host else None


class Frontier:
    """The URLs still to visit, first in, first out, without repeating one: ``page``'s.

    The requested URLs as given; it discovers nothing, so its harvest's visits
    tell it nothing. A crawl's is ``CrawlFrontier``.
    """

    crawling: ClassVar[bool] = False
    """Whether it takes the URLs its pages link to: a crawl's frontier, not ``page``'s."""

    def __init__(self, requested: Iterable[str]) -> None:
        self._queue: deque[QueuedUrl] = deque()
        self._seen: set[str] = set()
        for url in requested:
            self._add(url, Origin.REQUESTED)

    def __iter__(self) -> Iterator[QueuedUrl]:
        while self._queue:
            yield self._queue.popleft()

    def visited(
        self, record: PageRecord, *, fetched: bool, found: Iterable[DiscoveredUrl] = ()
    ) -> None:
        """Take note of a page visited, as ``record`` says, and of what it ``found``.

        ``fetched`` says whether it was fetched. ``page``'s frontier keeps
        nothing: its queue is the requested URLs.
        """

    def duplicate_of(
        self,
        queued: QueuedUrl,  # noqa: ARG002 - page's has no discovered URL
        final_url: str,  # noqa: ARG002
    ) -> Diagnostic | None:
        """The ``duplicate`` diagnostic of a discovered URL that ended at a harvested page.

        ``None`` for any other: always in ``page``, which discovers nothing.
        """
        return None

    def _add(self, url: str, origin: Origin, skip: Diagnostic | None = None) -> None:
        key = _key(url)
        if key in self._seen:
            return
        self._seen.add(key)
        self._queue.append(QueuedUrl(url, origin, skip))


class CrawlFrontier(Frontier):
    """A crawl's frontier: its seed, then what its pages discover in the crawl scope.

    Breadth first, each URL normalised (``url.normalise``) and visited once, up
    to the crawl's ``max_pages``. Its harvest tells it of each page it
    ``visited``: the page's final URL, whether it counts towards ``max_pages``,
    and what it discovered. Once the seed is visited, it queues the pages the
    sitemaps of the scope's host list, as ``sitemaps`` reads them.
    """

    crawling: ClassVar[bool] = True

    def __init__(self, seed: str, crawl: Crawl, *, sitemaps: SitemapReader) -> None:
        super().__init__((normalise(seed),))
        self._crawl = crawl
        self._sitemaps = sitemaps
        self._harvested: dict[str, str] = {}
        """Each harvested page's final URL, by its key, and its own URL."""
        self._fetched = 0
        self._https = False
        self.scope: CrawlScope | None = None
        """The crawl scope, known once its seed is visited."""

    def __iter__(self) -> Iterator[QueuedUrl]:
        for queued in super().__iter__():
            if queued.skip is None and self._max_pages_reached:
                yield replace(queued, skip=self._skipped_at_max_pages())
            else:
                yield queued

    def visited(
        self, record: PageRecord, *, fetched: bool, found: Iterable[DiscoveredUrl] = ()
    ) -> None:
        """Take note of a page visited, as ``record`` says, and of what it ``found``.

        ``fetched`` says whether it counts towards ``max_pages``. Its final URL
        is not queued again. The first page visited, the seed, sets the scope,
        the crawl's prefix's or its own, and after its discoveries come the
        pages of the sitemaps of the scope's host, on the seed's scheme.
        """
        self._fetched += fetched
        seed = self.scope is None
        scope = self.scope or self._scope_around(record.final_url or record.url)
        if record.final_url is not None:
            key = _key(normalise(record.final_url))
            self._seen.add(key)
            if record.outcome is Outcome.HARVESTED:
                self._harvested.setdefault(key, record.url)
        for each in found:
            self._discovered(each, scope)
        if seed:
            root = f"{'https' if self._https else 'http'}://{scope.host}/"
            for url in self._sitemaps(root, scope):
                self._discovered(DiscoveredUrl(url, Origin.SITEMAP), scope)

    def duplicate_of(self, queued: QueuedUrl, final_url: str) -> Diagnostic | None:
        """The ``duplicate`` diagnostic of a discovered URL that ended at a harvested page.

        ``None`` for any other, and always for a requested URL.
        """
        if queued.origin is Origin.REQUESTED:
            return None
        original = self._harvested.get(_key(normalise(final_url)))
        if original is None:
            return None
        return Diagnostic(Code.DUPLICATE, f"same final URL as {original}")

    @property
    def _max_pages_reached(self) -> bool:
        return self._fetched >= self._crawl.max_pages

    def _skipped_at_max_pages(self) -> Diagnostic:
        pages = self._crawl.max_pages
        return Diagnostic(
            Code.MAX_PAGES_REACHED, f"{pages} pages fetched (--max-pages {pages})"
        )

    def _scope_around(self, seed: str) -> CrawlScope:
        self.scope = CrawlScope.of(self._crawl.prefix or seed)
        self._https = urlsplit(seed).scheme.lower() == "https"
        return self.scope

    def _discovered(self, found: DiscoveredUrl, scope: CrawlScope) -> None:
        """Queue ``found`` if it is in ``scope``, a page, and new."""
        try:
            url = self._fetchable(normalise(found.url), scope)
        except ValueError:  # urlsplit refuses it
            return
        if url_problem(url) or not scope.contains(url):
            return
        media_type = _type_by_extension(url)
        if not _is_resource(media_type):
            self._add(url, found.origin, _unfetched(media_type))

    def _fetchable(self, url: str, scope: CrawlScope) -> str:
        """``url`` over https when the seed is, and it is on the scope's host over http."""
        parts = urlsplit(url)
        if self._https and parts.scheme == "http" and parts.netloc == scope.host:
            return "https" + url.removeprefix("http")
        return url


def _key(url: str) -> str:
    """What tells two URLs apart in a harvest: everything but the scheme."""
    return url.partition(":")[2]


def _type_by_extension(url: str) -> str | None:
    """The media type ``url``'s extension names in Python's table; ``None`` without one."""
    return MEDIA_TYPES.guess_file_type(urlsplit(url).path)[0]


def _is_resource(media_type: str | None) -> bool:
    """Whether a URL of ``media_type`` is loaded by pages: neither fetched nor recorded."""
    return media_type is not None and (
        media_type in RESOURCE_TYPES or media_type.partition("/")[0] in RESOURCE_KINDS
    )


def _unfetched(media_type: str | None) -> Diagnostic | None:
    """Why a URL of ``media_type`` is recorded unfetched; ``None`` for a page, fetched."""
    if media_type is None or media_type in FETCHED_TYPES:
        return None
    return Diagnostic(
        Code.UNSUPPORTED_CONTENT_TYPE, f"{media_type} by its extension, not fetched"
    )
