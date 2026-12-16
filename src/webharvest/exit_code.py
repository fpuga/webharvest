"""Exit codes of ``webharvest``, and the rule that picks one for a harvest (ticket 04)."""

from collections.abc import Sequence
from enum import IntEnum

from webharvest.manifest import Origin, Outcome, PageRecord


class ExitCode(IntEnum):
    SUCCESS = 0
    # The harvest failed for a reason outside webharvest (remote refusal, network).
    BUSINESS_ERROR = 1
    # Invalid usage or configuration, an internal error, an output directory that
    # cannot be written, or an interruption. argparse also exits 2.
    ANOMALY = 2
    # Some page harvested, but a requested URL was not, or a discovered URL failed.
    PARTIAL = 3


def exit_code_for(records: Sequence[PageRecord]) -> ExitCode:
    """The exit code of a harvest that ran to its end.

    Discovered URLs that were skipped, and diagnostics on harvested pages, never
    change it.
    """
    if not any(record.outcome is Outcome.HARVESTED for record in records):
        return ExitCode.BUSINESS_ERROR
    if any(_falls_short(record) for record in records):
        return ExitCode.PARTIAL
    return ExitCode.SUCCESS


def _falls_short(record: PageRecord) -> bool:
    if record.origin is Origin.REQUESTED:
        return record.outcome is not Outcome.HARVESTED
    return record.outcome is Outcome.FAILED
