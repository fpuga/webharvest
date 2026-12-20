"""The frontmatter: the YAML block at the top of a page's Markdown file.

Pure: which fields the output contract (``webharvest help output``) puts in
the block, in which order, and how they are written. ``webharvest.output``
writes the file.
"""

import json
from dataclasses import dataclass
from datetime import datetime

from webharvest.dates import timestamp
from webharvest.manifest import PageRecord
from webharvest.metadata import Metadata


@dataclass(frozen=True)
class Frontmatter:
    """The YAML block at the top of a page's Markdown file.

    It repeats part of the page's manifest record (URLs, status, diagnostic
    codes) and adds what only the file has: the page's metadata among it. A
    field that is ``None`` was not found and is omitted from the file.
    """

    page: PageRecord
    fetched_at: datetime
    metadata: Metadata
    extractor: str
    webharvest_version: str
    wayback_url: str | None = None
    """The capture a page from the Wayback Machine came from; ``None`` otherwise."""
    captured_at: datetime | None = None
    """When that capture was made."""

    def entries(self) -> tuple[tuple[str, object], ...]:
        """The fields as the file writes them: name and value, in the contract's order.

        Dates are ISO 8601 text. Diagnostics are codes only; the manifest has
        their details.
        """
        metadata = self.metadata.written()
        return (
            ("url", self.page.url),
            ("final_url", self.page.final_url),
            ("http_status", self.page.http_status),
            ("fetched_at", timestamp(self.fetched_at)),
            ("wayback_url", self.wayback_url),
            ("captured_at", timestamp(self.captured_at) if self.captured_at else None),
            ("title", metadata["title"]),
            ("author", metadata["author"]),
            ("date_published", metadata["date_published"]),
            ("date_modified", metadata["date_modified"]),
            ("language", metadata["language"]),
            ("extractor", self.extractor),
            (
                "diagnostics",
                tuple(diagnostic.code for diagnostic in self.page.diagnostics),
            ),
            ("webharvest_version", self.webharvest_version),
        )

    def yaml_block(self) -> str:
        """The fields as a YAML block between ``---`` lines, ending with a newline.

        Strings are written as JSON strings, which YAML reads as double-quoted
        scalars, so a URL or a title never needs escaping rules of its own.
        """
        lines = ["---"]
        lines.extend(
            f"{name}: {_yaml_value(value)}"
            for name, value in self.entries()
            if value is not None
        )
        lines.append("---")
        return "\n".join(lines) + "\n"


def _yaml_value(value: object) -> str:
    if isinstance(value, tuple):
        return "[" + ", ".join(_yaml_value(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False)
