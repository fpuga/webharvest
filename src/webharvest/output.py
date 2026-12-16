"""The output directory: one Markdown file per page with content, and the manifest.

The layout is the output contract's (ticket 04): ``DIR/manifest.json`` and a flat
``DIR/<slug>.md`` per harvested page.
"""

import json
import re
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from webharvest.manifest import PageRecord, RunInfo, manifest_json, timestamp


MANIFEST = "manifest.json"
PAGE_SUFFIX = ".md"
SLUG_MAX_CHARS = 100
"""Room for a readable host and path, far below a file system's 255-byte limit."""
NOT_IN_SLUG = re.compile(r"[^a-z0-9.]+")


class OutputDirError(Exception):
    """The output directory cannot be created or written; the message says which."""


@dataclass(frozen=True)
class Frontmatter:
    """The YAML block at the top of a page's Markdown file, in its field order.

    A field that is ``None`` was not found and is omitted from the file.
    """

    url: str
    final_url: str
    http_status: int
    fetched_at: datetime
    title: str | None
    author: str | None
    date_published: str | None
    date_modified: str | None
    language: str | None
    extractor: str
    diagnostics: tuple[str, ...]
    """Codes only; the manifest has their details."""
    webharvest_version: str


class OutputDir:
    """The directory a harvest fills. Created on construction."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._slugs: set[str] = set()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise OutputDirError(f"cannot create {path}: {error.strerror}") from None

    @property
    def manifest_path(self) -> Path:
        return self.path / MANIFEST

    def write_page(self, frontmatter: Frontmatter, markdown: str) -> str:
        """Write the page and return its file name, unique in this harvest."""
        name = self._unique_slug(frontmatter.final_url) + PAGE_SUFFIX
        text = f"{_yaml(frontmatter)}\n{markdown.strip()}\n"
        self._write(self.path / name, text)
        return name

    def write_manifest(self, records: Sequence[PageRecord], run: RunInfo) -> None:
        """Replace ``manifest.json`` at once: a reader never sees half of it."""
        self._write(self.manifest_path, manifest_json(records, run))

    def _unique_slug(self, url: str) -> str:
        base = slug(url)
        candidate, number = base, 1
        while candidate in self._slugs:
            number += 1
            candidate = f"{base}-{number}"
        self._slugs.add(candidate)
        return candidate

    def _write(self, target: Path, text: str) -> None:
        """Write to a temporary file beside ``target``, then rename it over ``target``."""
        try:
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=self.path, delete=False, suffix=".tmp"
            ) as file:
                file.write(text)
            Path(file.name).replace(target)
        except OSError as error:
            raise OutputDirError(f"cannot write {target}: {error.strerror}") from None


def slug(url: str) -> str:
    """A file name stem for ``url``: its host, path and query, readable.

    Lower case; every run of characters other than ``a-z``, ``0-9`` and ``.``
    becomes one ``-``; at most ``SLUG_MAX_CHARS``.
    """
    parts = urlsplit(url)
    text = f"{parts.hostname or ''}/{parts.path}?{parts.query}".lower()
    return NOT_IN_SLUG.sub("-", text)[:SLUG_MAX_CHARS].strip("-.") or "page"


def _yaml(frontmatter: Frontmatter) -> str:
    """The frontmatter as a YAML block between ``---`` lines.

    Strings are written as JSON strings, which YAML reads as double-quoted
    scalars, so a URL or a title never needs escaping rules of its own.
    """
    lines = ["---"]
    for field in fields(frontmatter):
        value = getattr(frontmatter, field.name)
        if value is None:
            continue
        lines.append(f"{field.name}: {_yaml_value(value)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def _yaml_value(value: object) -> str:
    if isinstance(value, datetime):
        return json.dumps(timestamp(value))
    if isinstance(value, tuple):
        return "[" + ", ".join(json.dumps(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False)
