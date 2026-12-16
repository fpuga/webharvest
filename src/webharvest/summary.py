"""The stdout summary of a harvest: an index of the manifest, for a reader (ticket 04).

One line per page, ordered failed, harvested with diagnostics, harvested clean,
skipped; capped at ``MAX_PAGE_LINES``; the last line is always the totals and
the manifest's path. The manifest stays the record.
"""

from collections import Counter
from dataclasses import dataclass
from itertools import groupby

from webharvest.diagnostics import Diagnostic
from webharvest.harvest import HarvestReport
from webharvest.manifest import Origin, Outcome, PageRecord


MAX_PAGE_LINES = 50
"""Lines for pages before the cap; failed pages, then requested ones, are kept first."""
DETAIL_MAX_CHARS = 60
OUTCOME_WIDTH = len(Outcome.HARVESTED)


@dataclass(frozen=True)
class _Line:
    text: str
    group: int
    """Where it is printed: failed, harvested with diagnostics, clean, skipped."""
    priority: int
    """What the cap keeps first: failed, then requested, then the rest."""
    pages: int
    position: int


def summary(report: HarvestReport) -> str:
    """The summary of ``report``, one line per page plus the totals; no final newline."""
    lines = _page_lines(report.records)
    kept = sorted(lines, key=lambda line: (line.priority, line.position))[
        :MAX_PAGE_LINES
    ]
    output = [
        line.text for line in sorted(kept, key=lambda line: (line.group, line.position))
    ]
    if omitted := sum(line.pages for line in lines) - sum(line.pages for line in kept):
        output.append(f"… {omitted} more pages in the manifest")
    output.append(_totals(report))
    return "\n".join(output)


def _page_lines(records: tuple[PageRecord, ...]) -> list[_Line]:
    """One line per page, except discovered URLs skipped for the same reason."""
    lines = [
        _Line(_text(record), _group(record), _priority(record), 1, position)
        for position, record in enumerate(records)
        if not _collapsible(record)
    ]
    collapsible = [
        (position, record)
        for position, record in enumerate(records)
        if _collapsible(record)
    ]
    by_reason = sorted(collapsible, key=lambda item: _reason(item[1]))
    for reason, group in groupby(by_reason, key=lambda item: _reason(item[1])):
        members = list(group)
        position, first = min(members, key=lambda item: item[0])
        text = (
            _text(first)
            if len(members) == 1
            else _row(Outcome.SKIPPED, f"{len(members)} discovered URLs", reason)
        )
        lines.append(_Line(text, _group(first), 2, len(members), position))
    return lines


def _collapsible(record: PageRecord) -> bool:
    return record.outcome is Outcome.SKIPPED and record.origin is not Origin.REQUESTED


def _reason(record: PageRecord) -> str:
    return _diagnostics(record.diagnostics)


def _text(record: PageRecord) -> str:
    where = f"{record.file}  {record.url}" if record.file else record.url
    return _row(record.outcome, where, _diagnostics(record.diagnostics))


def _row(outcome: Outcome, where: str, diagnostics: str) -> str:
    row = f"{outcome:<{OUTCOME_WIDTH}}  {where}"
    return f"{row}  {diagnostics}" if diagnostics else row


def _diagnostics(diagnostics: tuple[Diagnostic, ...]) -> str:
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


def _group(record: PageRecord) -> int:
    if record.outcome is Outcome.FAILED:
        return 0
    if record.outcome is Outcome.HARVESTED:
        return 1 if record.diagnostics else 2
    return 3


def _priority(record: PageRecord) -> int:
    if record.outcome is Outcome.FAILED:
        return 0
    return 1 if record.origin is Origin.REQUESTED else 2


def _totals(report: HarvestReport) -> str:
    counts = Counter(record.outcome for record in report.records)
    return (
        f"{counts[Outcome.HARVESTED]} harvested, {counts[Outcome.FAILED]} failed,"
        f" {counts[Outcome.SKIPPED]} skipped. Manifest: {report.manifest}"
    )
