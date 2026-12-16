"""The frontier: the URLs a harvest will visit, in order, each once.

``page`` and ``crawl`` share one loop over a ``Frontier`` (ADR 0001); ``page``
loads the requested URLs with discovery off.
"""

from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from webharvest.manifest import Origin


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
