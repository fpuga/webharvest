"""The frontier: the URLs a harvest will visit, in order, each once.

``page`` and ``crawl`` share one loop over a ``Frontier`` (ADR 0001); ``page``
loads the requested URLs with discovery off.
"""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from urllib.parse import urlsplit

from webharvest.manifest import Origin


FETCHABLE_SCHEMES = ("http", "https")
FIRST_PRINTABLE = 0x20
DELETE = 0x7F


@dataclass(frozen=True)
class QueuedUrl:
    url: str
    origin: Origin


class Frontier:
    """The URLs still to visit, first in, first out, without repeating one."""

    def __init__(self, requested: Iterable[str]) -> None:
        self._queue: deque[QueuedUrl] = deque()
        self._seen: set[str] = set()
        for url in requested:
            self._add(url, Origin.REQUESTED)

    def __iter__(self) -> Iterator[QueuedUrl]:
        while self._queue:
            yield self._queue.popleft()

    def _add(self, url: str, origin: Origin) -> None:
        if url in self._seen:
            return
        self._seen.add(url)
        self._queue.append(QueuedUrl(url, origin))


def url_problem(url: str) -> str | None:
    """Why ``url`` cannot be fetched, or ``None`` when it can.

    The fetcher reports an unsupported scheme as a ``connection_error``, and
    httpx rejects some malformed URLs with an exception of its own: both are
    checked here, before any fetch.
    """
    if any(ord(char) < FIRST_PRINTABLE or ord(char) == DELETE for char in url):
        return "it contains a control character"
    try:
        parts = urlsplit(url)
        _ = parts.port  # raises on a port that is not a number in 0-65535
    except ValueError as error:
        return str(error)
    if parts.scheme not in FETCHABLE_SCHEMES:
        return "not an http or https URL"
    if not parts.hostname:
        return "no host"
    return None
