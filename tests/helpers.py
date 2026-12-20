"""Shared by the tests: fixture loaders, ``Response`` builders and raw-socket servers."""

import contextlib
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from webharvest.fetch import Response


FIXTURES = Path(__file__).parent / "fixtures"
QUEUE_FILLERS = 4
"""Connections that fill a listening socket's queue, whatever the kernel's slack."""
SCRIPTED_PAGE = (
    "<html><body><main id='out'></main><script>document.getElementById('out')"
    ".innerHTML = '<h1>Pricing</h1><p>Team: 99 USD.</p>'</script></body></html>"
)
"""A page whose content its script writes: empty until rendered, a signal fires."""


def load_fixture(pattern: str, name: str) -> str:
    """Return the hand-reduced HTML fixture ``fixtures/<pattern>/<name>``."""
    return (FIXTURES / pattern / name).read_text(encoding="utf-8")


def http_response(
    url: str, body: bytes, *, status: int = 200, headers: dict[str, str] | None = None
) -> Response:
    """A ``Response`` with exactly ``headers``, as a server answering ``url`` sends it.

    For a body that is not HTML, or one without ``Content-Type``. For a redirected
    one, ``dataclasses.replace`` its ``final_url``.
    """
    return Response(
        url=url, final_url=url, status=status, headers=headers or {}, body=body
    )


def html_response(
    url: str,
    html: str = "<html><body><main><p>Content</p></main></body></html>",
    *,
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> Response:
    """An ``http_response`` with an HTML body, typed ``text/html`` unless ``headers`` say."""
    return http_response(
        url,
        html.encode(),
        status=status,
        headers={"content-type": "text/html; charset=utf-8", **(headers or {})},
    )


def text_response(
    url: str,
    body: bytes = b"# Docs\n",
    *,
    content_type: str = "text/plain; charset=utf-8",
) -> Response:
    """An ``http_response`` with a text page's body, typed ``content_type``."""
    return http_response(url, body, headers={"content-type": content_type})


CHALLENGES: dict[str, tuple[int, dict[str, str]]] = {
    # Status and headers seen in the corpus (ticket 03): Quest/Toad and wiki.idera.com.
    "aws-waf": (202, {"x-amzn-waf-action": "challenge", "server": "CloudFront"}),
    "cloudflare": (403, {"cf-mitigated": "challenge", "server": "cloudflare"}),
}


def challenge_response(url: str, vendor: Literal["aws-waf", "cloudflare"]) -> Response:
    """The challenge page a WAF or anti-bot service answers instead of ``url``."""
    status, headers = CHALLENGES[vendor]
    return html_response(
        url,
        "<html><body><script src='challenge.js'></script></body></html>",
        status=status,
        headers=headers,
    )


@contextmanager
def hanging_up_server() -> Iterator[str]:
    """The URL of a server that reads each request and closes without answering."""
    with socket.create_server(("127.0.0.1", 0)) as server:

        def hang_up() -> None:
            with contextlib.suppress(OSError):  # the server closed: the test is over
                while True:
                    connection, _ = server.accept()
                    with connection:
                        connection.recv(65536)

        thread = threading.Thread(target=hang_up, daemon=True)
        thread.start()
        try:
            yield _url(server)
        finally:
            server.shutdown(socket.SHUT_RDWR)
    thread.join()


def closed_port_url() -> str:
    """The URL of a local port nobody listens on: a connect is refused."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        return _url(server)


def _url(server: socket.socket) -> str:
    host, port = server.getsockname()
    return f"http://{host}:{port}/"


@contextmanager
def unanswered_connect_server() -> Iterator[str]:
    """The URL of a server whose connection queue is full: a connect never completes.

    Linux drops the SYN of a connection that does not fit in a listening
    socket's backlog, so the client waits as it would for an unreachable host
    (probed on Linux 6.14, 2026-12-16; other systems may refuse instead).
    """
    with socket.create_server(("127.0.0.1", 0), backlog=0) as server:
        queued = [socket.socket() for _ in range(QUEUE_FILLERS)]
        try:
            for filler in queued:
                filler.setblocking(False)  # noqa: FBT003
                with contextlib.suppress(BlockingIOError):
                    filler.connect(server.getsockname())
            yield _url(server)
        finally:
            for filler in queued:
                filler.close()
