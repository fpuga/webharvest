"""Read the benchmark corpus: the manifest and the captured snapshots.

The format of both is documented in ``corpus/README.md``; the paths come from
``corpus/capture.py``, which writes them. ``bench/replay.py`` serves the
snapshots to webharvest's ``harvest``.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from bench.model import Page
from corpus.capture import MANIFEST, SNAPSHOTS
from webharvest.decode import decode
from webharvest.media_type import is_text_page, parse_media_type
from webharvest.render import Rendered


STATIC = "static"
RENDERED = "rendered"
REPLAY = "replay"
"""Every snapshot of the corpus, served to webharvest's ``harvest``: no single file."""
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
    live_only: bool = False
    """Cannot be scored from the snapshots alone."""
    max_pages: int | None = None
    """A ``discovery`` case's ``--max-pages``; ``None`` for the CLI's default."""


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


class TextPageError(SkippedError):
    """The case's page is a text page, not HTML: rule in ``bench/README.md`` ("Text pages")."""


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
            live_only=entry.get("live_only", False),
            max_pages=entry.get("max_pages"),
        )
        for entry in data["cases"]
    ]


def manifest_sha256(manifest: Path = MANIFEST) -> str:
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


def read_meta(directory: Path) -> dict | None:
    """A case's ``meta.json``, ``None`` when the case was never captured."""
    meta_file = directory / "meta.json"
    if not meta_file.exists():
        return None
    return json.loads(meta_file.read_text(encoding="utf-8"))


def load_snapshot(case: Case, root: Path = SNAPSHOTS) -> Snapshot:
    directory = root / case.id
    meta = read_meta(directory)
    if meta is None:
        raise SkippedError("no snapshot: run `uv run corpus/capture.py`")
    page = meta["page"]
    return Snapshot(
        case_id=case.id,
        directory=directory,
        final_url=page.get("final_url") or case.url,
        error_kind=page.get("error_kind"),
        content_type=page.get("headers", {}).get("content-type", ""),
    )


def extra_urls_sha256(case: Case, root: Path = SNAPSHOTS) -> str | None:
    """One sha256 over the files a case captured for its extra URLs, ``None`` without any.

    ``REPLAY`` reads them, besides ``page.html`` and ``rendered.html``.
    """
    directory = root / case.id
    extra = (read_meta(directory) or {}).get("extra", [])
    files = [record["file"] for record in extra if record.get("file")]
    if not files:
        return None
    digest = hashlib.sha256()
    for file in files:
        file_digest = hashlib.sha256((directory / file).read_bytes()).hexdigest()
        digest.update(f"{file} {file_digest}\n".encode())
    return digest.hexdigest()


def has_input(case: Case, input_kind: str, root: Path = SNAPSHOTS) -> bool:
    return (root / case.id / INPUT_FILES[input_kind]).exists()


def load_page(case: Case, input_kind: str, root: Path = SNAPSHOTS) -> tuple[Page, str]:
    """Return the extractor input for a case and the sha256 of its file.

    Raises ``SkippedError`` when the case has nothing to extract from.
    """
    snapshot = load_snapshot(case, root)
    _skip_unrecurred_drop(case, snapshot)
    path = snapshot.directory / INPUT_FILES[input_kind]
    if not path.exists():
        reason = snapshot.error_kind or f"no {path.name}"
        raise SkippedError(f"no response body ({reason})")
    raw = path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    if input_kind == STATIC:
        html = decode(raw, snapshot.content_type)
        return Page(case_id=case.id, url=snapshot.final_url, html=html), sha256
    rendered = captured_render(snapshot.directory, case.url, raw)
    return Page(case_id=case.id, url=rendered.final_url, html=rendered.html), sha256


def check_html(case: Case, root: Path = SNAPSHOTS) -> None:
    """Raise ``TextPageError`` when the captured ``Content-Type`` is a text page's.

    Decided as ``harvest`` decides it, by ``webharvest.media_type``, so a text
    case needs no manifest key of its own.
    """
    media_type = parse_media_type(load_snapshot(case, root).content_type)
    if is_text_page(media_type):
        raise TextPageError(
            f"text page ({media_type}): only webharvest@replay harvests it"
        )


def check_replayable(case: Case, root: Path = SNAPSHOTS) -> None:
    """Raise ``SkippedError`` when ``harvest`` cannot be scored on the case offline."""
    if case.live_only:
        raise SkippedError("live only: the snapshots cannot answer this case")
    _skip_unrecurred_drop(case, load_snapshot(case, root))


def _skip_unrecurred_drop(case: Case, snapshot: Snapshot) -> None:
    if (
        case.expect.get("diagnostic") == "connect_timeout"
        and snapshot.error_kind != "connect_timeout"
    ):
        # corpus/README.md: the expected diagnostic only applies when the drop recurs.
        raise SkippedError("conditional: the connect timeout did not recur at capture")


def captured_render(directory: Path, url: str, html: bytes) -> Rendered:
    """The render captured in ``directory`` for ``url``, its DOM ``html``.

    The capture keeps no response headers for the render, so ``headers`` is
    empty.
    """
    har = (read_meta(directory) or {}).get("har", {})
    return Rendered(
        final_url=har.get("final_url") or url,
        http_status=har.get("status") or 200,
        headers={},
        # Chrome serialises the rendered DOM as UTF-8.
        html=html.decode("utf-8", errors="replace"),
        waited_for=har.get("wait_condition", "unknown"),
    )
