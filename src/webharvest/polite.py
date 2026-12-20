"""Politeness: requests to one host spaced out, and one retry after a short ``Retry-After``.

``PoliteFetcher`` wraps the ``Fetcher`` that every request of a harvest goes
through (pages, images, ``robots.txt``), so that requests to one host start at
least an interval apart, and a host that asks for a short pause gets one more
try after it. The values are constants, out of ``--help``: an agent sees them
only in an ``info`` log or a diagnostic's ``detail``.

Its own module, not ``fetch.py``, because it needs the gate's challenge rule,
and the gate needs ``fetch.Response``.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from webharvest.fetch import Fetcher, FetchError, Response
from webharvest.gate import challenge


logger = logging.getLogger(__name__)

MIN_INTERVAL_S = 1.0
"""Time between the starts of two requests to one host."""
MAX_CRAWL_DELAY_S = 10.0
"""The longest ``Crawl-delay`` honoured: a 60 s one would make a crawl look hung."""
RETRY_STATUSES = frozenset({429, 503})
MAX_RETRY_AFTER_S = 60.0
"""The longest ``Retry-After`` waited for; a longer one is the agent's call."""


@dataclass(frozen=True)
class Clock:
    """The clock a harvest waits on: ``time.sleep`` and ``time.monotonic`` but in tests."""

    sleep: Callable[[float], None]
    monotonic: Callable[[], float]


class PoliteFetcher:
    """A ``Fetcher`` that starts requests to one host ``min_interval`` apart.

    Or a host's ``Crawl-delay``, once handed over with ``honour_crawl_delay``.
    A 429 or 503 with a ``Retry-After`` of ``MAX_RETRY_AFTER_S`` or less is
    tried once more after it, and the wait holds back every request to that
    host. Never a challenge, whatever its status, nor a fetch without a
    response: retrying a timeout would double its deadline. The second
    attempt's ``retried_after`` is the wait it actually had, which the host's
    interval can make longer than the ``Retry-After``.

    It waits on ``clock``. A request counts from its start, whether it got
    a response or not. Requests take turns by host, unless ``turn_of`` says
    which requests share a turn: the name it gives a URL's turn is the one
    the waits are logged with.
    """

    def __init__(
        self,
        inner: Fetcher,
        min_interval: float,
        clock: Clock,
        *,
        turn_of: Callable[[str], str] | None = None,
    ) -> None:
        self._inner = inner
        self._min_interval = min_interval
        self._sleep = clock.sleep
        self._monotonic = clock.monotonic
        self._turn_of = turn_of or host
        self._last_start: dict[str, float] = {}
        self._interval: dict[str, float] = {}
        self._held_until: dict[str, float] = {}

    def honour_crawl_delay(self, url: str, crawl_delay: float | None) -> None:
        """Space the requests of ``url``'s turn by its ``robots.txt`` ``Crawl-delay``.

        Only above ``min_interval``, and never more than ``MAX_CRAWL_DELAY_S``.
        When sites that share a turn (on another scheme or port, or hosts that
        ``turn_of`` puts together) differ, the longest wins.
        """
        turn = self._turn_of(url)
        interval = min(max(crawl_delay or 0.0, self._min_interval), MAX_CRAWL_DELAY_S)
        self._interval[turn] = max(interval, self._interval.get(turn, interval))

    def fetch(self, url: str) -> Response:
        turn = self._turn_of(url)
        response = self._fetch_in_turn(url, turn)
        delay = _retry_delay(response)
        if delay is None:
            return response
        self._held_until[turn] = self._monotonic() + delay
        waited = self._wait_turn(turn)
        try:
            retried = self._start(url, turn)
        except FetchError as error:
            raise FetchError(error.diagnostic.after_retry(waited)) from error
        return replace(retried, retried_after=waited)

    def take_turn(self, url: str) -> None:
        """Wait for ``url``'s host's turn and count it, for a request made elsewhere.

        A render's navigation is made by the browser, not by this fetcher, but
        it is a request to the host like any other.
        """
        turn = self._turn_of(url)
        self._wait_turn(turn)
        self._last_start[turn] = self._monotonic()

    def _fetch_in_turn(self, url: str, turn: str) -> Response:
        self._wait_turn(turn)
        return self._start(url, turn)

    def _start(self, url: str, turn: str) -> Response:
        self._last_start[turn] = self._monotonic()
        return self._inner.fetch(url)

    def _wait_turn(self, turn: str) -> float:
        """Sleep until it is ``turn``'s turn; return the seconds slept."""
        last = self._last_start.get(turn)
        if last is None:
            return 0.0
        interval = self._interval.get(turn, self._min_interval)
        due = max(last + interval, self._held_until.get(turn, last))
        wait = due - self._monotonic()
        if wait <= 0:
            return 0.0
        logger.info("waiting %.1f s for %s", wait, turn)
        self._sleep(wait)
        return wait


def host(url: str) -> str:
    """The host a URL's request goes to, in lower case, without its port."""
    return urlsplit(url).hostname or ""


def _retry_delay(response: Response) -> float | None:
    """The seconds to wait before trying ``response``'s URL again, or ``None``."""
    if response.status not in RETRY_STATUSES or challenge(response):
        return None
    delay = _retry_after(response)
    if delay is None or delay > MAX_RETRY_AFTER_S:
        return None
    return delay


def _retry_after(response: Response) -> float | None:
    """The seconds ``response``'s ``Retry-After`` asks for; ``None`` without a valid one.

    Either a number of seconds or an HTTP date (RFC 9110 §10.2.3). A date counts
    from the response's own ``Date``, the server's clock, else from ours; a
    past one is ``0``.
    """
    value = response.headers.get("retry-after", "").strip()
    if value.isascii() and value.isdigit():
        return float(value)
    until = _http_date(value)
    if until is None:
        return None
    now = _http_date(response.headers.get("date", "")) or datetime.now(UTC)
    return max((until - now).total_seconds(), 0.0)


def _http_date(value: str) -> datetime | None:
    """An HTTP date as an aware date-time; one without a zone (``-0000``) is UTC."""
    try:
        parsed = parsedate_to_datetime(value)
    except TypeError, ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
