"""Fixture loaders and builders shared by the tests."""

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


def load_fixture(pattern: str, name: str) -> str:
    """Return the hand-reduced HTML fixture ``fixtures/<pattern>/<name>``."""
    return (FIXTURES / pattern / name).read_text(encoding="utf-8")


def html_response(
    url: str,
    html: str = "<html><body><main><p>Content</p></main></body></html>",
    *,
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> Response:
    """A ``Response`` with an HTML body, as a server answering ``url`` sends it.

    For a redirected one, ``dataclasses.replace`` its ``final_url``.
    """
    return Response(
        url=url,
        final_url=url,
        status=status,
        headers={"content-type": "text/html; charset=utf-8", **(headers or {})},
        body=html.encode(),
    )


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
        yield _url(server)
        server.shutdown(socket.SHUT_RDWR)
    thread.join()


def _url(server: socket.socket) -> str:
    host, port = server.getsockname()
    return f"http://{host}:{port}/"


@contextmanager
def unanswered_connect_server() -> Iterator[str]:
    """The URL of a server whose connection queue is full: a connect never completes.

    Linux drops the SYN of a connection that does not fit in a listening
    socket's backlog, so the client waits as it would for an unreachable host.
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
