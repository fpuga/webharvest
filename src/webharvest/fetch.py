"""The ``Fetcher`` port and its HTTP adapter: one GET, its response, or why there was none.

A response is returned whatever its status: deciding what a 4xx/5xx or a
challenge means is the gate's job (``webharvest.gate``). Only a fetch that got no
response raises, with the diagnostic that says why. This is the only module
that imports httpx (``ruff.toml``).
"""

import socket
import ssl
import time
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from typing import Protocol, Self
from urllib.parse import urlsplit

import httpx

from webharvest.diagnostics import Code, Diagnostic
from webharvest.media_type import parse_media_type


# The user agent, the headers and the timeouts are fixed, out of --help.
# The CLI does not pass the timeouts; the tests shorten them.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)
CONNECT_TIMEOUT_S = 10.0
READ_TIMEOUT_S = 30.0
"""Longest wait for each read of the response, not for the whole of it."""
DEADLINE_S = 60.0
"""Longest time for a whole fetch, from the request to the body's last byte."""
FETCHABLE_SCHEMES = ("http", "https")
MAX_PORT = 65535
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
    """Header names in lower case; a repeated header's values joined with ``, ``."""
    body: bytes
    retried_after: float | None = None
    """The seconds waited before this second attempt; ``None`` for a first one."""

    @property
    def media_type(self) -> str:
        """The ``Content-Type`` without its parameters, in lower case; ``""`` without one."""
        return parse_media_type(self.headers.get("content-type", ""))

    @property
    def reason_phrase(self) -> str:
        """Its status's standard reason phrase (``Service Unavailable``)."""
        try:
            return HTTPStatus(self.status).phrase
        except ValueError:
            return "non-standard status"


def url_problem(url: str) -> str | None:
    """Why ``url`` cannot be fetched, or ``None`` when it can.

    Parsed by httpx's own parser, the one ``HttpxFetcher`` uses, so that a URL
    checked here never fails as malformed inside a fetch: httpx rejects those
    with ``httpx.InvalidURL``, or idna's errors for a bad international host,
    neither of them an ``httpx.HTTPError``. The fetcher would also report an
    unsupported scheme as a ``connection_error``. Parsed by the standard
    library's ``urlsplit`` too, which ``robots.py`` uses on every URL fetched,
    and which refuses some URLs httpx takes, such as an unclosed ``[``.
    """
    try:
        parsed = httpx.URL(url)
        host = parsed.host  # decoded on access: where idna raises
        urlsplit(url)
    except (httpx.InvalidURL, ValueError) as error:  # idna's errors are ValueErrors
        return str(error)
    if parsed.scheme not in FETCHABLE_SCHEMES:
        return "not an http or https URL"
    if not host:
        return "no host"
    if parsed.port is not None and parsed.port > MAX_PORT:
        return f"port {parsed.port} out of range"
    return None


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
    """A ``Fetcher`` over one ``httpx.Client``, open inside its ``with`` block only."""

    def __init__(
        self,
        *,
        connect_timeout: float = CONNECT_TIMEOUT_S,
        read_timeout: float = READ_TIMEOUT_S,
        deadline: float = DEADLINE_S,
    ) -> None:
        self._timeout = httpx.Timeout(read_timeout, connect=connect_timeout)
        self._deadline = deadline
        self._client: httpx.Client | None = None

    def __enter__(self) -> Self:
        self._client = httpx.Client(
            headers=BROWSER_HEADERS, follow_redirects=True, timeout=self._timeout
        )
        return self

    def __exit__(self, *exc_info: object) -> None:
        self._open_client.close()
        self._client = None

    @property
    def _open_client(self) -> httpx.Client:
        if self._client is None:
            raise RuntimeError("HttpxFetcher is used outside its with block")
        return self._client

    def fetch(self, url: str) -> Response:
        started = time.monotonic()
        try:
            with self._open_client.stream("GET", url) as response:
                body = self._read_body(response, started)
        except httpx.HTTPError as error:
            raise FetchError(self._diagnostic(error)) from error
        return Response(
            url=url,
            final_url=str(response.url),
            status=response.status_code,
            headers=dict(response.headers.items()),
            body=body,
        )

    def _read_body(self, response: httpx.Response, started: float) -> bytes:
        """The body, read chunk by chunk until the deadline counted from ``started``.

        httpx has no total timeout (0.29.0: ``httpx.Timeout`` bounds each read
        only), so a server that drips bytes would never be cut off without it.
        """
        chunks = []
        for chunk in response.iter_bytes():
            if time.monotonic() - started > self._deadline:
                raise FetchError(
                    Diagnostic(
                        Code.READ_TIMEOUT,
                        f"response not complete within {self._deadline:g} s",
                    )
                )
            chunks.append(chunk)
        return b"".join(chunks)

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
    """The low-level error under httpx's (``socket.gaierror``, ``ssl.SSLError``…).

    Follows ``__context__`` even where a traceback would not: httpcore's pool
    re-raises with ``from None`` (httpcore 1.0.9), which keeps the low-level
    error only as context.
    """
    while (inner := error.__cause__ or error.__context__) is not None:
        error = inner
    return error
