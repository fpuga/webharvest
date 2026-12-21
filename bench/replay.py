"""Serve the corpus' snapshots to webharvest's ``harvest`` as its network.

``SnapshotFetcher`` is its ``Fetcher`` and ``SnapshotRenderer`` its
``Renderer``. What they answer for a URL nobody captured decides what a
``discovery`` case measures: ``bench/README.md``, "What ``SnapshotFetcher``
answers".
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from bench.corpus import (
    INPUT_FILES,
    RENDERED,
    SNAPSHOTS,
    Case,
    captured_render,
    read_meta,
)
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import FetchError, Response
from webharvest.render import Rendered, RenderError
from webharvest.url import normalise


ERROR_KINDS = {
    "dns_error": Code.DNS_ERROR,
    "connect_timeout": Code.CONNECT_TIMEOUT,
    "timeout": Code.READ_TIMEOUT,
    "connect_error": Code.CONNECTION_ERROR,
    "network_error": Code.CONNECTION_ERROR,
}
"""The diagnostic of each failure ``corpus/capture.py`` records (``error_kind``)."""
PLACEHOLDER_TYPE = "text/plain; charset=utf-8"


@dataclass(frozen=True)
class _Captured:
    """One response the capture saved: a case's page or one of its extra URLs."""

    final_url: str
    status: int
    headers: dict[str, str]
    file: Path | None
    error_kind: str | None
    error: str


class SnapshotFetcher:
    """A webharvest ``Fetcher`` that answers from the corpus' snapshots.

    A URL any case captured, as its page or an extra URL, requested or final,
    is answered as captured: its final URL, status, saved headers and body, or
    the ``FetchError`` of the capture's failure. A URL nobody captured is
    answered by its kind: ``robots.txt`` and sitemaps (``.xml``) with a 404,
    which allows everything and lists nothing; any other URL, a page a crawl
    discovered, with a placeholder text page, harvested without content of its
    own.
    """

    def __init__(self, cases: Iterable[Case], root: Path = SNAPSHOTS) -> None:
        self._captured: dict[str, _Captured] = {}
        for case in cases:
            meta = read_meta(root / case.id)
            if meta is not None:
                self._index(root / case.id, meta)

    def _index(self, directory: Path, meta: dict) -> None:
        for record in [meta["page"], *meta.get("extra", [])]:
            if record.get("error_kind") == "robots_disallowed":
                continue  # not fetched at capture: as if not captured
            file = record.get("file")
            captured = _Captured(
                final_url=record.get("final_url") or record["requested_url"],
                status=record.get("status") or 0,
                headers=record.get("headers", {}),
                file=directory / file if file else None,
                error_kind=record.get("error_kind"),
                error=record.get("error", ""),
            )
            for url in (record["requested_url"], captured.final_url):
                self._captured.setdefault(normalise(url), captured)

    def fetch(self, url: str) -> Response:
        captured = self._captured.get(normalise(url))
        if captured is None:
            return _uncaptured(url)
        if captured.error_kind is not None:
            code = ERROR_KINDS.get(captured.error_kind, Code.CONNECTION_ERROR)
            raise FetchError(Diagnostic(code, f"captured: {captured.error}"))
        body = captured.file.read_bytes() if captured.file else b""
        return Response(
            url=url,
            final_url=captured.final_url,
            status=captured.status,
            headers=captured.headers,
            body=body,
        )


def _uncaptured(url: str) -> Response:
    path = urlsplit(url).path
    if path == "/robots.txt" or path.endswith(".xml"):
        return Response(url, url, 404, {"content-type": PLACEHOLDER_TYPE}, b"")
    body = f"Not captured in the corpus: {url}\n".encode()
    return Response(url, url, 200, {"content-type": PLACEHOLDER_TYPE}, body)


class SnapshotRenderer:
    """A webharvest ``Renderer`` that serves the DOM Chrome rendered at capture.

    ``rendered.html`` and the ``har`` block of ``meta.json``, written by
    ``corpus/capture.py --har`` for the ``har: true`` cases, looked up by the
    case's URL.
    """

    def __init__(self, cases: Iterable[Case], root: Path = SNAPSHOTS) -> None:
        self._directories = {case.url: root / case.id for case in cases}

    def render(self, url: str) -> Rendered:
        directory = self._directories.get(url)
        if directory is None or not (directory / INPUT_FILES[RENDERED]).exists():
            detail = f"no {INPUT_FILES[RENDERED]} captured for {url}"
            raise RenderError(Diagnostic(Code.RENDER_ERROR, detail))
        html = (directory / INPUT_FILES[RENDERED]).read_bytes()
        return captured_render(directory, url, html)
