"""The output directory: one Markdown file per page with content, and the manifest.

The layout is the output contract's (ticket 04): ``DIR/manifest.json`` and a flat
``DIR/<slug>.md`` per harvested page.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from webharvest.manifest import PageRecord, RunInfo, manifest_json, timestamp


MANIFEST = "manifest.json"
PAGE_SUFFIX = ".md"
TEMPORARY_SUFFIX = ".tmp"
SLUG_MAX_CHARS = 100
"""Room for a readable host and path, far below a file system's 255-byte limit."""
NOT_IN_SLUG = re.compile(r"[^a-z0-9.]+")


class OutputDirError(Exception):
    """The output directory cannot be created or written; the message says which."""


@dataclass(frozen=True)
class Frontmatter:
    """The YAML block at the top of a page's Markdown file.

    It repeats part of the page's manifest record (URLs, status, diagnostic
    codes) and adds what only the file has. A field that is ``None`` was not
    found and is omitted from the file.
    """

    page: PageRecord
    fetched_at: datetime
    title: str | None
    author: str | None
    date_published: str | None
    date_modified: str | None
    language: str | None
    extractor: str
    webharvest_version: str

    def entries(self) -> tuple[tuple[str, object], ...]:
        """The fields as the file writes them: name and value, in the contract's order.

        Diagnostics are codes only; the manifest has their details.
        """
        return (
            ("url", self.page.url),
            ("final_url", self.page.final_url),
            ("http_status", self.page.http_status),
            ("fetched_at", self.fetched_at),
            ("title", self.title),
            ("author", self.author),
            ("date_published", self.date_published),
            ("date_modified", self.date_modified),
            ("language", self.language),
            ("extractor", self.extractor),
            (
                "diagnostics",
                tuple(diagnostic.code for diagnostic in self.page.diagnostics),
            ),
            ("webharvest_version", self.webharvest_version),
        )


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
        return manifest_path(self.path)

    def write_page(self, frontmatter: Frontmatter, markdown: str) -> str:
        """Write the page and return its file name, unique in this harvest.

        The name is the slug of the page's final URL: the address of its content.
        """
        page = frontmatter.page
        name = self._unique_slug(page.final_url or page.url) + PAGE_SUFFIX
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
        """Write a temporary file beside ``target``, then rename it over ``target``.

        Opened as any file, so it gets the permissions of the umask; removed if
        the write fails or is interrupted.
        """
        temporary = target.with_name(f".{target.name}{TEMPORARY_SUFFIX}")
        try:
            temporary.write_text(text, encoding="utf-8")
            temporary.replace(target)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise OutputDirError(f"cannot write {target}: {error.strerror}") from None
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise


def manifest_path(directory: Path) -> Path:
    """Where the manifest of a harvest into ``directory`` is."""
    return directory / MANIFEST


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
    lines.extend(
        f"{name}: {_yaml_value(value)}"
        for name, value in frontmatter.entries()
        if value is not None
    )
    lines.append("---")
    return "\n".join(lines) + "\n"


def _yaml_value(value: object) -> str:
    if isinstance(value, datetime):
        return json.dumps(timestamp(value))
    if isinstance(value, tuple):
        return "[" + ", ".join(_yaml_value(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False)
