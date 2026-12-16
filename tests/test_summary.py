from datetime import UTC, datetime
from pathlib import Path

import pytest

from webharvest.diagnostics import Code, Diagnostic
from webharvest.harvest import HarvestReport
from webharvest.manifest import Origin, Outcome, PageRecord, RunInfo
from webharvest.summary import MAX_PAGE_LINES, summary


pytestmark = pytest.mark.unit

RUN = RunInfo("0.1.0", "page", datetime(2026, 12, 16, tzinfo=UTC))
MANIFEST = Path("out/manifest.json")
NOT_FOUND = Diagnostic(Code.HTTP_ERROR, "Not Found")
PDF = Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, "PDF, not processed")


def record(
    name: str,
    outcome: Outcome,
    *diagnostics: Diagnostic,
    origin: Origin = Origin.REQUESTED,
) -> PageRecord:
    url = f"https://example.com/{name}"
    harvested = outcome is Outcome.HARVESTED
    return PageRecord(
        url=url,
        final_url=url,
        origin=origin,
        outcome=outcome,
        http_status=200,
        file=f"example.com-{name}.md" if harvested else None,
        diagnostics=diagnostics,
    )


def lines(*records: PageRecord) -> list[str]:
    return summary(HarvestReport(records, RUN, MANIFEST)).splitlines()


def test_one_line_per_page_with_its_file_url_and_diagnostics():
    assert lines(
        record("a", Outcome.HARVESTED), record("b", Outcome.FAILED, NOT_FOUND)
    ) == [
        "failed     https://example.com/b  http_error (Not Found)",
        "harvested  example.com-a.md  https://example.com/a",
        "1 harvested, 1 failed, 0 skipped. Manifest: out/manifest.json",
    ]


def test_failed_then_harvested_with_diagnostics_then_clean_then_skipped():
    loss = Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.52")

    assert lines(
        record("skipped", Outcome.SKIPPED, PDF),
        record("clean", Outcome.HARVESTED),
        record("loss", Outcome.HARVESTED, loss),
        record("failed", Outcome.FAILED, NOT_FOUND),
    )[:-1] == [
        "failed     https://example.com/failed  http_error (Not Found)",
        (
            "harvested  example.com-loss.md  https://example.com/loss"
            "  suspected_loss (text coverage 0.52)"
        ),
        "harvested  example.com-clean.md  https://example.com/clean",
        (
            "skipped    https://example.com/skipped"
            "  unsupported_content_type (PDF, not processed)"
        ),
    ]


def test_several_diagnostics_are_separated_by_semicolons():
    unavailable = Diagnostic(Code.WAYBACK_UNAVAILABLE, "no capture")

    [line, _] = lines(record("a", Outcome.FAILED, NOT_FOUND, unavailable))

    assert line.endswith("http_error (Not Found); wayback_unavailable (no capture)")


def test_a_long_detail_is_shortened():
    long = Diagnostic(Code.CONNECTION_ERROR, "x" * 200)

    [line, _] = lines(record("a", Outcome.FAILED, long))

    assert line.endswith(" connection_error (" + "x" * 59 + "…)")


def test_discovered_urls_skipped_for_the_same_reason_share_one_line():
    limit = Diagnostic(Code.MAX_PAGES_REACHED, "limit 40")
    discovered = [
        record(f"d{n}", Outcome.SKIPPED, limit, origin=Origin.LINK) for n in range(3)
    ]

    assert lines(record("a", Outcome.HARVESTED), *discovered) == [
        "harvested  example.com-a.md  https://example.com/a",
        "skipped    3 discovered URLs  max_pages_reached (limit 40)",
        "1 harvested, 0 failed, 3 skipped. Manifest: out/manifest.json",
    ]


def test_requested_urls_skipped_for_the_same_reason_keep_their_lines():
    output = lines(
        record("a.pdf", Outcome.SKIPPED, PDF), record("b.pdf", Outcome.SKIPPED, PDF)
    )

    assert output[:-1] == [
        "skipped    https://example.com/a.pdf  unsupported_content_type (PDF, not processed)",
        "skipped    https://example.com/b.pdf  unsupported_content_type (PDF, not processed)",
    ]


def test_a_lone_discovered_skip_keeps_its_url():
    output = lines(record("d", Outcome.SKIPPED, PDF, origin=Origin.LINK))

    assert output[0].startswith("skipped    https://example.com/d  ")


class TestCap:
    def test_past_the_cap_failed_and_requested_lines_are_kept_first(self):
        discovered = [
            record(f"d{n}", Outcome.HARVESTED, origin=Origin.LINK)
            for n in range(MAX_PAGE_LINES)
        ]
        failed = record("failed", Outcome.FAILED, NOT_FOUND, origin=Origin.LINK)

        output = lines(record("seed", Outcome.HARVESTED), *discovered, failed)

        assert len(output) == MAX_PAGE_LINES + 2
        assert output[0].startswith("failed     https://example.com/failed")
        assert output[1] == "harvested  example.com-seed.md  https://example.com/seed"
        assert "https://example.com/d0" in output[2]
        assert output[-2] == "… 2 more pages in the manifest"
        assert output[-1] == (
            f"{MAX_PAGE_LINES + 1} harvested, 1 failed, 0 skipped."
            " Manifest: out/manifest.json"
        )

    def test_at_the_cap_nothing_is_left_out(self):
        pages = [record(f"p{n}", Outcome.HARVESTED) for n in range(MAX_PAGE_LINES)]

        output = lines(*pages)

        assert len(output) == MAX_PAGE_LINES + 1
        assert not any(line.startswith("…") for line in output)
