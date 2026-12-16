"""The stdout summary of a harvest: an index of the manifest, for a reader (ticket 04).

One line per page, ordered failed, harvested with diagnostics, harvested clean,
skipped; capped at ``MAX_PAGE_LINES``; the last line is always the totals and
the manifest's path. The manifest stays the record.
"""

from collections import Counter
from dataclasses import dataclass, replace
from enum import IntEnum
from pathlib import Path

from webharvest.diagnostics import Diagnostic
from webharvest.manifest import Manifest, Origin, Outcome, PageRecord


MAX_PAGE_LINES = 50
"""Lines for pages before the cap; failed pages, then requested ones, are kept first."""
DETAIL_MAX_CHARS = 60
OUTCOME_WIDTH = len(Outcome.HARVESTED)


class _Section(IntEnum):
    """Where a line is printed."""

    FAILED = 0
    HARVESTED_WITH_DIAGNOSTICS = 1
    HARVESTED = 2
    SKIPPED = 3


class _CapPriority(IntEnum):
    """Which lines the cap keeps first: lower first."""

    FAILED = 0
    REQUESTED = 1
    OTHER = 2


@dataclass(frozen=True)
class _Line:
    text: str
    section: _Section
    cap_priority: _CapPriority
    pages: int
    """How many pages the line stands for: more than one for collapsed skips."""
    position: int
    """Of its (first) page in the manifest."""


def summary(manifest: Manifest, manifest_path: Path) -> str:
    """The summary of ``manifest``, one line per page plus the totals; no final newline.

    ``manifest_path`` is where the manifest was written, for the totals' line.
    """
    lines = _page_lines(manifest.records)
    kept = sorted(lines, key=lambda line: (line.cap_priority, line.position))[
        :MAX_PAGE_LINES
    ]
    output = [
        line.text
        for line in sorted(kept, key=lambda line: (line.section, line.position))
    ]
    if omitted := sum(line.pages for line in lines) - sum(line.pages for line in kept):
        output.append(f"… {omitted} more pages in the manifest")
    output.append(_totals(manifest, manifest_path))
    return "\n".join(output)


def _page_lines(records: tuple[PageRecord, ...]) -> list[_Line]:
    """One line per page, except discovered URLs skipped for the same reason."""
    lines: list[_Line] = []
    skips: dict[str, list[tuple[int, PageRecord]]] = {}
    for position, record in enumerate(records):
        if _collapsible(record):
            reason = _diagnostic_text(record.diagnostics)
            skips.setdefault(reason, []).append((position, record))
        else:
            lines.append(_page_line(record, position))
    for reason, members in skips.items():
        position, first = members[0]
        line = _page_line(first, position)
        if len(members) > 1:
            where = f"{len(members)} discovered URLs"
            line = replace(
                line,
                text=_format_row(Outcome.SKIPPED, where, reason),
                pages=len(members),
            )
        lines.append(line)
    return lines


def _collapsible(record: PageRecord) -> bool:
    return record.outcome is Outcome.SKIPPED and record.origin is not Origin.REQUESTED


def _page_line(record: PageRecord, position: int) -> _Line:
    """The line for ``record`` alone, with where it is printed and its priority."""
    return _Line(
        _page_row(record), _section(record), _cap_priority(record), 1, position
    )


def _page_row(record: PageRecord) -> str:
    """The text of the line for ``record`` alone."""
    where = f"{record.file}  {record.url}" if record.file else record.url
    return _format_row(record.outcome, where, _diagnostic_text(record.diagnostics))


def _format_row(outcome: Outcome, where: str, diagnostics: str) -> str:
    """One line's columns: outcome, where (file and URL, or a count), diagnostics."""
    row = f"{outcome:<{OUTCOME_WIDTH}}  {where}"
    return f"{row}  {diagnostics}" if diagnostics else row


def _diagnostic_text(diagnostics: tuple[Diagnostic, ...]) -> str:
    return "; ".join(
        f"{diagnostic.code} ({_shorten(diagnostic.detail)})"
        if diagnostic.detail
        else diagnostic.code
        for diagnostic in diagnostics
    )


def _shorten(detail: str) -> str:
    if len(detail) <= DETAIL_MAX_CHARS:
        return detail
    return detail[: DETAIL_MAX_CHARS - 1] + "…"


def _section(record: PageRecord) -> _Section:
    if record.outcome is Outcome.FAILED:
        return _Section.FAILED
    if record.outcome is Outcome.SKIPPED:
        return _Section.SKIPPED
    if record.diagnostics:
        return _Section.HARVESTED_WITH_DIAGNOSTICS
    return _Section.HARVESTED


def _cap_priority(record: PageRecord) -> _CapPriority:
    if record.outcome is Outcome.FAILED:
        return _CapPriority.FAILED
    return (
        _CapPriority.REQUESTED
        if record.origin is Origin.REQUESTED
        else _CapPriority.OTHER
    )


def _totals(manifest: Manifest, manifest_path: Path) -> str:
    counts = Counter(record.outcome for record in manifest.records)
    return (
        f"{counts[Outcome.HARVESTED]} harvested, {counts[Outcome.FAILED]} failed,"
        f" {counts[Outcome.SKIPPED]} skipped. Manifest: {manifest_path}"
    )
