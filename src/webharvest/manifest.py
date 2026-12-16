"""The manifest: the record of every page in a harvest, and its JSON (ticket 04).

The source of truth for the pages' outcomes and diagnostics; the Markdown files
and the stdout summary repeat parts of it.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from webharvest.diagnostics import Diagnostic


class Outcome(StrEnum):
    """What happened to one URL (``CONTEXT.md``)."""

    HARVESTED = "harvested"
    """Content saved."""
    FAILED = "failed"
    """The site or the network prevented getting content."""
    SKIPPED = "skipped"
    """webharvest chose not to process it."""


class Origin(StrEnum):
    """How a URL entered the harvest: named by the agent, or found by a crawl."""

    REQUESTED = "requested"
    LINK = "link"
    SITEMAP = "sitemap"
    IFRAME = "iframe"


@dataclass(frozen=True)
class PageRecord:
    """One URL of the harvest and its outcome."""

    url: str
    """As requested or discovered, before redirects."""
    final_url: str | None
    """The URL that answered, after redirects; ``None`` without a response."""
    origin: Origin
    outcome: Outcome
    http_status: int | None
    """``None`` without an HTTP response."""
    file: str | None
    """The Markdown file, relative to the output directory; ``None`` unless harvested."""
    diagnostics: tuple[Diagnostic, ...]


@dataclass(frozen=True)
class RunInfo:
    """What the manifest says about the run as a whole."""

    webharvest_version: str
    command: str
    """The subcommand: ``page``."""
    started_at: datetime


@dataclass(frozen=True)
class Manifest:
    """The record of every page in a harvest: what ``manifest.json`` holds.

    Its content only: where it is written is the output directory's business
    (``webharvest.output.manifest_path``).
    """

    records: tuple[PageRecord, ...]
    """One per page, in the order they were visited."""
    run: RunInfo


def manifest_json(manifest: Manifest) -> str:
    """The content of ``manifest.json``: the run block, then one record per page."""
    run = manifest.run
    document = {
        "run": {
            "webharvest_version": run.webharvest_version,
            "command": run.command,
            "started_at": timestamp(run.started_at),
        },
        "pages": [_record_json(record) for record in manifest.records],
    }
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def timestamp(moment: datetime) -> str:
    """``moment`` in UTC, ISO 8601 to the second: ``2026-12-16T09:30:00Z``."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _record_json(record: PageRecord) -> dict[str, object]:
    return {
        "url": record.url,
        "final_url": record.final_url,
        "origin": record.origin,
        "outcome": record.outcome,
        "http_status": record.http_status,
        "file": record.file,
        "diagnostics": [
            {"code": diagnostic.code, "detail": diagnostic.detail}
            for diagnostic in record.diagnostics
        ],
    }
