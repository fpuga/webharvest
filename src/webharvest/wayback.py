"""The Wayback Machine: the latest capture of a URL, as it was archived (ticket 32).

``Wayback`` asks archive.org's availability API for a URL's latest capture and
fetches it in its ``id_`` form, which serves the page as it was captured,
without the Wayback Machine's banner or rewritten links.
"""

import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit

from webharvest.dates import timestamp
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import Fetcher, FetchError, Response
from webharvest.gate import FIRST_ERROR_STATUS, gate
from webharvest.polite import Clock, PoliteFetcher, host
from webharvest.url import CaptureUrl


MIN_INTERVAL_S = 3.0
"""Time between the starts of two requests to any archive.org host (ticket 20).

Under the strictest limit known (24 a minute, the CDX API's), with margin.
"""
AVAILABILITY_API = "https://archive.org/wayback/available"
"""Answers with the latest capture of a URL when it is given no timestamp."""
AS_CAPTURED = "id_"
"""The flag of a capture's URL that serves the page as it was captured."""
ARCHIVE_ORG = "archive.org"
TIMESTAMP_FORMAT = "%Y%m%d%H%M%S"
"""A capture's timestamp, in UTC."""
TIMESTAMP_DIGITS = 14
LOOKUP = "archive.org lookup"
"""How a lookup's failure starts its detail."""


@dataclass(frozen=True)
class Capture:
    """A URL's latest capture in the Wayback Machine, fetched."""

    wayback_url: str
    """The ``id_`` URL the capture was fetched from."""
    captured_at: datetime
    response: Response


class WaybackUnavailableError(Exception):
    """The Wayback Machine gave no capture to harvest; ``detail`` says why."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class _NotACaptureError(ValueError):
    """An availability API answer that does not describe a capture."""


@dataclass(frozen=True)
class _Closest:
    """The capture the availability API names: where, when, and what it archived."""

    id_url: str
    """Its URL in the ``id_`` form, which serves the page as it was captured."""
    captured_at: datetime
    archived_status: int | None
    """The HTTP status the capture archived; ``None`` when the API gives none."""

    @property
    def archived_an_error(self) -> bool:
        status = self.archived_status
        return status is not None and status >= FIRST_ERROR_STATUS


class Wayback:
    """A client of the Wayback Machine, over the ``Fetcher`` it is given."""

    def __init__(self, fetcher: Fetcher) -> None:
        self.fetcher = fetcher
        """What it fetches through: also what reaches the images of a capture."""

    @classmethod
    def politely(cls, fetcher: Fetcher, clock: Clock) -> Wayback:
        """A client whose requests to archive.org start ``MIN_INTERVAL_S`` apart.

        Over its own ``PoliteFetcher`` on ``clock``, where every archive.org
        host shares one turn: the lookup, the capture and any request to its
        subdomains. A short ``Retry-After`` holds back all of them.
        """
        polite = PoliteFetcher(fetcher, MIN_INTERVAL_S, clock, turn_of=_turn)
        return cls(polite)

    def capture(self, url: str) -> Capture:
        """``url``'s latest capture, fetched in its ``id_`` form.

        Raises ``WaybackUnavailableError`` when there is none to harvest, and
        for archive.org's own URLs, which are not looked up. A capture that
        redirects, to the capture of another URL or moment, is the one it ends at.
        """
        if is_archive_org(url):
            raise WaybackUnavailableError("an archive.org URL: not looked up")
        closest = self._lookup(url)
        if closest.archived_an_error:
            raise WaybackUnavailableError(
                f"the latest capture, of {timestamp(closest.captured_at)},"
                f" archived a {closest.archived_status} status"
            )
        step = f"capture {closest.id_url}"
        response = self._fetched(closest.id_url, step)
        if refused := gate(response):
            raise _unavailable(step, refused[0])
        return Capture(
            wayback_url=response.final_url,
            captured_at=_served_at(response.final_url) or closest.captured_at,
            response=response,
        )

    def _lookup(self, url: str) -> _Closest:
        """The latest capture of ``url`` the availability API names."""
        lookup = self._fetched(f"{AVAILABILITY_API}?url={quote(url, safe='')}", LOOKUP)
        # The gate's rules for a page, but for its type: the answer is JSON.
        if (refused := gate(lookup)) and (
            refused[0].code is not Code.UNSUPPORTED_CONTENT_TYPE
        ):
            raise _unavailable(LOOKUP, refused[0])
        try:
            closest = _closest(lookup.body)
        except ValueError:
            raise WaybackUnavailableError(
                f"{LOOKUP}: an answer that does not describe a capture"
            ) from None
        if closest is None:
            raise WaybackUnavailableError("no capture in the Wayback Machine")
        return closest

    def _fetched(self, url: str, step: str) -> Response:
        """``url``'s response; raises ``WaybackUnavailableError`` without one."""
        try:
            return self.fetcher.fetch(url)
        except FetchError as error:
            raise _unavailable(step, error.diagnostic) from None


def _closest(body: bytes) -> _Closest | None:
    """The capture an availability API answer names; ``None`` when it names none.

    Raises ``ValueError`` for an answer that is not one, its timestamp included.
    """
    answer = json.loads(body)
    captures = answer.get("archived_snapshots") if isinstance(answer, dict) else None
    if not isinstance(captures, dict):
        raise _NotACaptureError("no archived_snapshots object")
    closest = captures.get("closest")
    if not closest:
        return None
    if not isinstance(closest, dict):
        raise _NotACaptureError("closest is not an object")
    if closest.get("available") is False:
        return None
    capture = CaptureUrl.parse(str(closest.get("url", "")))
    if capture is None:
        raise _NotACaptureError("not a capture's URL")
    status = str(closest.get("status", ""))
    return _Closest(
        id_url=str(replace(capture, flag=AS_CAPTURED)),
        captured_at=_date(capture.moment),
        archived_status=int(status) if status.isdecimal() else None,
    )


def is_archive_org(url: str) -> bool:
    """Whether ``url`` is on archive.org or one of its subdomains."""
    hostname = urlsplit(url).hostname or ""
    return hostname == ARCHIVE_ORG or hostname.endswith(f".{ARCHIVE_ORG}")


def _turn(url: str) -> str:
    """The turn a request takes: archive.org's for all its hosts, else its host's."""
    return ARCHIVE_ORG if is_archive_org(url) else host(url)


def _date(capture_timestamp: str) -> datetime:
    """A capture's full timestamp as the UTC moment it names; raises ``ValueError``."""
    if len(capture_timestamp) != TIMESTAMP_DIGITS:
        raise ValueError(f"not a full timestamp: {capture_timestamp!r}")
    return datetime.strptime(capture_timestamp, TIMESTAMP_FORMAT).replace(tzinfo=UTC)


def _served_at(url: str) -> datetime | None:
    """When the capture at ``url`` was made, if its URL names a full timestamp."""
    if (capture := CaptureUrl.parse(url)) is None:
        return None
    try:
        return _date(capture.moment)
    except ValueError:
        return None


def _unavailable(step: str, failure: Diagnostic) -> WaybackUnavailableError:
    """Why ``step`` gave no capture: its failure's code, then its detail."""
    return WaybackUnavailableError(f"{step}: {failure.code}: {failure.detail}")
