"""The ``Fetcher`` port: one HTTP GET, its response, or why there was none.

A response is returned whatever its status: deciding what a 4xx/5xx or a
challenge means is the gate's job (``webharvest.gate``). Only a fetch that got no
response raises, with the diagnostic that says why. ``HttpxFetcher`` is the only
module that imports httpx (ruff ``TID251``).
"""

import socket
import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, Self

import httpx

from webharvest.diagnostics import Code, Diagnostic


# Fixed until the access options are decided (ticket 20).
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)
CONNECT_TIMEOUT_S = 10.0
READ_TIMEOUT_S = 30.0
"""Longest wait for each read of the response, not for the whole of it."""
BROWSER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass(frozen=True)
class Response:
    """What a server answered to a GET, whatever its status."""

    url: str
    """The URL that was requested."""
    final_url: str
    """The URL that answered, after redirects."""
    status: int
    headers: Mapping[str, str]
    """Header names in lower case."""
    body: bytes


class FetchError(Exception):
    """The fetch got no response; ``diagnostic`` says why."""

    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(f"{diagnostic.code}: {diagnostic.detail}")
        self.diagnostic = diagnostic


class Fetcher(Protocol):
    def fetch(self, url: str) -> Response:
        """GET ``url``, following redirects; raise ``FetchError`` without a response."""
        ...


class HttpxFetcher:
    """A ``Fetcher`` over one ``httpx.Client``; use it as a context manager."""

    def __init__(
        self,
        *,
        connect_timeout: float = CONNECT_TIMEOUT_S,
        read_timeout: float = READ_TIMEOUT_S,
    ) -> None:
        self._timeout = httpx.Timeout(read_timeout, connect=connect_timeout)
        self._client = httpx.Client(
            headers=BROWSER_HEADERS, follow_redirects=True, timeout=self._timeout
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._client.close()

    def fetch(self, url: str) -> Response:
        try:
            response = self._client.get(url)
        except httpx.HTTPError as error:
            raise FetchError(self._diagnostic(error)) from error
        return Response(
            url=url,
            final_url=str(response.url),
            status=response.status_code,
            headers=dict(response.headers.items()),
            body=response.content,
        )

    def _diagnostic(self, error: httpx.HTTPError) -> Diagnostic:
        if isinstance(error, httpx.ConnectTimeout):
            return Diagnostic(
                Code.CONNECT_TIMEOUT,
                f"no connection within {self._timeout.connect:g} s",
            )
        # A GET has no body to time out writing, and one fetch at a time never
        # waits for the pool: any other timeout is a read.
        if isinstance(error, httpx.TimeoutException):
            return Diagnostic(
                Code.READ_TIMEOUT,
                f"no data from the server for {self._timeout.read:g} s",
            )
        return _network_diagnostic(error)


def _network_diagnostic(error: httpx.HTTPError) -> Diagnostic:
    """By the low-level error, not the message: ``capture.py`` matched resolver texts.

    Every failure that is neither DNS nor TLS (refused, reset, a server that hangs
    up, a redirect loop) is a ``connection_error``, with the error's text as detail.
    """
    cause = _root_cause(error)
    if isinstance(cause, socket.gaierror):
        return Diagnostic(Code.DNS_ERROR, str(cause))
    if isinstance(cause, ssl.SSLError):
        return Diagnostic(Code.TLS_ERROR, str(cause))
    return Diagnostic(Code.CONNECTION_ERROR, str(cause))


def _root_cause(error: BaseException) -> BaseException:
    """The low-level error under httpx's: httpcore keeps it as context, not cause."""
    while (inner := error.__cause__ or error.__context__) is not None:
        error = inner
    return error
