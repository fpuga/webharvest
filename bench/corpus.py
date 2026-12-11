"""Read the benchmark corpus: the manifest and the captured snapshots.

The format of both is documented in ``corpus/README.md``; the paths come from
``corpus/capture.py``, which writes them.
"""

import codecs
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from bench.model import Page
from corpus.capture import MANIFEST, SNAPSHOTS


STATIC = "static"
RENDERED = "rendered"
INPUT_FILES = {STATIC: "page.html", RENDERED: "rendered.html"}
HEADER_CHARSET = re.compile(r"""charset\s*=\s*["']?([^\s;"']+)""", re.IGNORECASE)
META_CHARSET = re.compile(
    rb"""<meta[^>]*?charset\s*=\s*["']?([^\s;"'/>]+)""", re.IGNORECASE
)
PRESCAN_BYTES = 1024
"""How far a browser looks for ``<meta charset>`` (HTML standard, "prescan")."""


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
    charset: str | None
    """The ``content-type`` header's charset label, if any."""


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
    content_type = page.get("headers", {}).get("content-type", "")
    charset = match.group(1) if (match := HEADER_CHARSET.search(content_type)) else None
    return Snapshot(
        case_id=case.id,
        directory=directory,
        final_url=page.get("final_url") or case.url,
        error_kind=page.get("error_kind"),
        charset=charset,
    )


def _encoding(raw: bytes, header_charset: str | None) -> str:
    """The page's encoding as a browser picks it, minus BOM sniffing.

    The header's charset, else a ``<meta charset>`` in the first
    ``PRESCAN_BYTES``, else UTF-8. An unknown label is skipped.
    """
    meta = META_CHARSET.search(raw[:PRESCAN_BYTES])
    labels = (
        header_charset,
        meta.group(1).decode("ascii", "replace") if meta else None,
    )
    for label in labels:
        if not label:
            continue
        try:
            return codecs.lookup(label).name
        except LookupError:
            continue
    return "utf-8"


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
    # Chrome serialises the rendered DOM as UTF-8.
    encoding = _encoding(raw, snapshot.charset) if input_kind == STATIC else "utf-8"
    html = raw.decode(encoding, errors="replace")
    return Page(case_id=case.id, url=snapshot.final_url, html=html), hashlib.sha256(
        raw
    ).hexdigest()
