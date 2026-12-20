"""Read the benchmark corpus: the manifest and the captured snapshots.

The format of both is documented in ``corpus/README.md``; the paths come from
``corpus/capture.py``, which writes them.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml

from bench.model import Page
from corpus.capture import MANIFEST, SNAPSHOTS
from webharvest.decode import decode
from webharvest.diagnostics import Code, Diagnostic
from webharvest.render import Rendered, RenderError


STATIC = "static"
RENDERED = "rendered"
INPUT_FILES = {STATIC: "page.html", RENDERED: "rendered.html"}


@dataclass(frozen=True)
class Case:
    """One manifest entry."""

    id: str
    url: str
    kind: str
    status: str
    patterns: tuple[str, ...]
    expect: dict


@dataclass(frozen=True)
class Snapshot:
    """What ``corpus/capture.py`` saved for one case."""

    case_id: str
    directory: Path
    final_url: str
    error_kind: str | None
    content_type: str
    """The ``content-type`` header's value, ``""`` without one."""


class SkippedError(Exception):
    """A case cannot be scored offline with this input; the message says why."""


def load_cases(manifest: Path = MANIFEST) -> list[Case]:
    data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    return [
        Case(
            id=entry["id"],
            url=entry["url"],
            kind=entry["kind"],
            status=entry["status"],
            patterns=tuple(entry.get("patterns", [])),
            expect=entry.get("expect", {}),
        )
        for entry in data["cases"]
    ]


def manifest_sha256(manifest: Path = MANIFEST) -> str:
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


def load_snapshot(case: Case, root: Path = SNAPSHOTS) -> Snapshot:
    directory = root / case.id
    meta_file = directory / "meta.json"
    if not meta_file.exists():
        raise SkippedError("no snapshot: run `uv run corpus/capture.py`")
    page = json.loads(meta_file.read_text(encoding="utf-8"))["page"]
    return Snapshot(
        case_id=case.id,
        directory=directory,
        final_url=page.get("final_url") or case.url,
        error_kind=page.get("error_kind"),
        content_type=page.get("headers", {}).get("content-type", ""),
    )


def has_input(case: Case, input_kind: str, root: Path = SNAPSHOTS) -> bool:
    return (root / case.id / INPUT_FILES[input_kind]).exists()


def load_page(case: Case, input_kind: str, root: Path = SNAPSHOTS) -> tuple[Page, str]:
    """Return the extractor input for a case and the sha256 of its file.

    Raises ``SkippedError`` when the case has nothing to extract from.
    """
    snapshot = load_snapshot(case, root)
    if (
        case.expect.get("diagnostic") == "connect_timeout"
        and snapshot.error_kind != "connect_timeout"
    ):
        # corpus/README.md: the expected diagnostic only applies when the drop recurs.
        raise SkippedError("conditional: the connect timeout did not recur at capture")
    path = snapshot.directory / INPUT_FILES[input_kind]
    if not path.exists():
        reason = snapshot.error_kind or f"no {path.name}"
        raise SkippedError(f"no response body ({reason})")
    raw = path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    if input_kind == STATIC:
        html = decode(raw, snapshot.content_type)
        return Page(case_id=case.id, url=snapshot.final_url, html=html), sha256
    rendered = _captured_render(snapshot.directory, case.url, raw)
    return Page(case_id=case.id, url=rendered.final_url, html=rendered.html), sha256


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
        return _captured_render(directory, url, html)


def _captured_render(directory: Path, url: str, html: bytes) -> Rendered:
    """The render captured in ``directory`` for ``url``, its DOM ``html``.

    The capture keeps no response headers for the render, so ``headers`` is
    empty.
    """
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    har = meta.get("har", {})
    return Rendered(
        final_url=har.get("final_url") or url,
        http_status=har.get("status") or 200,
        headers={},
        # Chrome serialises the rendered DOM as UTF-8.
        html=html.decode("utf-8", errors="replace"),
        waited_for=har.get("wait_condition", "unknown"),
    )
