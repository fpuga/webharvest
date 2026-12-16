import pytest

from webharvest.exit_code import ExitCode, exit_code_for
from webharvest.manifest import Origin, Outcome, PageRecord


pytestmark = pytest.mark.unit


def record(outcome: Outcome, origin: Origin = Origin.REQUESTED) -> PageRecord:
    return PageRecord(
        url="https://example.com/",
        final_url=None,
        origin=origin,
        outcome=outcome,
        http_status=None,
        file=None,
        diagnostics=(),
    )


HARVESTED = record(Outcome.HARVESTED)
FAILED = record(Outcome.FAILED)
SKIPPED = record(Outcome.SKIPPED)


@pytest.mark.parametrize(
    ("records", "expected"),
    [
        ([HARVESTED], ExitCode.SUCCESS),
        ([HARVESTED, HARVESTED], ExitCode.SUCCESS),
        ([FAILED], ExitCode.BUSINESS_ERROR),
        ([SKIPPED], ExitCode.BUSINESS_ERROR),
        ([FAILED, SKIPPED], ExitCode.BUSINESS_ERROR),
        ([], ExitCode.BUSINESS_ERROR),
        ([HARVESTED, FAILED], ExitCode.PARTIAL),
        ([HARVESTED, SKIPPED], ExitCode.PARTIAL),
    ],
)
def test_requested_urls(records, expected):
    assert exit_code_for(records) == expected


@pytest.mark.parametrize(
    ("discovered", "expected"),
    [
        (Outcome.HARVESTED, ExitCode.SUCCESS),
        (Outcome.SKIPPED, ExitCode.SUCCESS),
        (Outcome.FAILED, ExitCode.PARTIAL),
    ],
)
def test_a_discovered_url_changes_the_code_only_when_it_failed(discovered, expected):
    records = [HARVESTED, record(discovered, Origin.LINK)]

    assert exit_code_for(records) == expected


def test_discovered_pages_alone_harvested_are_partial_if_the_seed_failed():
    records = [FAILED, record(Outcome.HARVESTED, Origin.SITEMAP)]

    assert exit_code_for(records) == ExitCode.PARTIAL
