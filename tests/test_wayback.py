import dataclasses
import json
from datetime import UTC, datetime

import pytest

from tests.helpers import challenge_response, html_response
from webharvest.diagnostics import Code
from webharvest.wayback import Wayback, WaybackUnavailableError


pytestmark = pytest.mark.unit

URL = "https://example.com/docs/intro?lang=en"
LOOKUP = (
    "https://archive.org/wayback/available?url=https%3A%2F%2Fexample.com"
    "%2Fdocs%2Fintro%3Flang%3Den"
)
CAPTURE = "https://web.archive.org/web/20240712145119id_/https://example.com/docs/intro?lang=en"


def lookup_answer(closest: dict | None) -> bytes:
    """What archive.org's availability API answers: the closest capture, if any."""
    snapshots = {"closest": closest} if closest is not None else {}
    return json.dumps({"url": URL, "archived_snapshots": snapshots}).encode()


def found(
    timestamp: str = "20240712145119", original: str = URL, status: str = "200"
) -> bytes:
    return lookup_answer(
        {
            "status": status,
            "available": True,
            "url": f"http://web.archive.org/web/{timestamp}/{original}",
            "timestamp": timestamp,
        }
    )


def respond_json(fetcher, url: str, body: bytes, status: int = 200) -> None:
    fetcher.respond(
        html_response(
            url,
            body.decode(),
            status=status,
            headers={"content-type": "application/json"},
        )
    )


class TestCapture:
    def test_the_latest_capture_is_fetched_without_the_wayback_banner(
        self, fake_fetcher
    ):
        respond_json(fake_fetcher, LOOKUP, found())
        fake_fetcher.respond(html_response(CAPTURE, "<p>Archived</p>"))

        capture = Wayback(fake_fetcher).capture(URL)

        assert capture.wayback_url == CAPTURE
        assert capture.captured_at == datetime(2024, 7, 12, 14, 51, 19, tzinfo=UTC)
        assert capture.response.body == b"<p>Archived</p>"
        assert fake_fetcher.calls == [LOOKUP, CAPTURE]

    def test_a_url_without_a_capture_is_unavailable(self, fake_fetcher):
        respond_json(fake_fetcher, LOOKUP, lookup_answer(None))

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == "no capture in the Wayback Machine"
        assert fake_fetcher.calls == [LOOKUP]

    def test_a_redirected_capture_takes_the_url_and_date_it_ends_at(self, fake_fetcher):
        moved = "https://web.archive.org/web/20240801000000id_/https://example.com/new"
        respond_json(fake_fetcher, LOOKUP, found())
        fake_fetcher.respond(
            dataclasses.replace(html_response(CAPTURE, "<p>New</p>"), final_url=moved)
        )

        capture = Wayback(fake_fetcher).capture(URL)

        assert capture.wayback_url == moved
        assert capture.captured_at == datetime(2024, 8, 1, tzinfo=UTC)

    @pytest.mark.parametrize(
        "final_url",
        [
            "https://web.archive.org/web/2024id_/https://example.com/new",
            "https://web.archive.org/web/20241399000000id_/https://example.com/new",
            "https://example.com/new",
        ],
        ids=["partial moment", "invalid date", "not a capture's URL"],
    )
    def test_a_capture_that_ends_at_no_full_moment_keeps_the_lookups_date(
        self, fake_fetcher, final_url
    ):
        respond_json(fake_fetcher, LOOKUP, found())
        fake_fetcher.respond(
            dataclasses.replace(html_response(CAPTURE), final_url=final_url)
        )

        capture = Wayback(fake_fetcher).capture(URL)

        assert capture.captured_at == datetime(2024, 7, 12, 14, 51, 19, tzinfo=UTC)

    def test_the_capture_of_an_http_url_is_fetched_as_archived(self, fake_fetcher):
        respond_json(
            fake_fetcher,
            LOOKUP,
            found(original="http://example.com/docs/intro?lang=en"),
        )
        archived = (
            "https://web.archive.org/web/20240712145119id_/"
            "http://example.com/docs/intro?lang=en"
        )
        fake_fetcher.respond(html_response(archived))

        assert Wayback(fake_fetcher).capture(URL).wayback_url == archived

    def test_an_archive_org_url_is_not_looked_up(self, fake_fetcher):
        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(CAPTURE)

        assert raised.value.detail == "an archive.org URL: not looked up"
        assert fake_fetcher.calls == []


class TestLookupFailure:
    def test_a_lookup_without_a_response_says_its_code(self, fake_fetcher):
        fake_fetcher.fail(LOOKUP, Code.DNS_ERROR, "Name or service not known")

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == (
            "archive.org lookup: dns_error: Name or service not known"
        )

    def test_a_lookup_with_an_error_status_says_its_code(self, fake_fetcher):
        respond_json(fake_fetcher, LOOKUP, b"busy", status=503)

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == (
            "archive.org lookup: http_error: Service Unavailable"
        )

    def test_a_challenged_lookup_says_so(self, fake_fetcher):
        fake_fetcher.respond(challenge_response(LOOKUP, "cloudflare"))

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == (
            "archive.org lookup: challenge: Cloudflare (cf-mitigated: challenge)"
        )

    @pytest.mark.parametrize(
        "answer",
        [
            b"<html><body>Maintenance</body></html>",
            b'{"url": "https://example.com/"}',
            b'{"archived_snapshots": []}',
            lookup_answer({"timestamp": "20240712145119"}),
            lookup_answer({"url": "https://example.com/", "timestamp": "2024"}),
            found(timestamp="20241399000000"),
            found(timestamp="2024"),
            b'{"archived_snapshots": {"closest": ["a list"]}}',
        ],
        ids=[
            "not json",
            "no snapshots",
            "snapshots not an object",
            "no url",
            "url not a capture",
            "invalid date",
            "partial timestamp",
            "closest not an object",
        ],
    )
    def test_an_answer_that_is_not_a_capture_says_so(self, fake_fetcher, answer):
        respond_json(fake_fetcher, LOOKUP, answer)

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == (
            "archive.org lookup: an answer that does not describe a capture"
        )
        assert fake_fetcher.calls == [LOOKUP]

    def test_a_capture_not_available_is_no_capture(self, fake_fetcher):
        respond_json(fake_fetcher, LOOKUP, lookup_answer({"available": False}))

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == "no capture in the Wayback Machine"


class TestCaptureFailure:
    def test_a_capture_without_a_response_says_its_code(self, fake_fetcher):
        respond_json(fake_fetcher, LOOKUP, found())
        fake_fetcher.fail(
            CAPTURE, Code.READ_TIMEOUT, "no data from the server for 30 s"
        )

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == (
            f"capture {CAPTURE}: read_timeout: no data from the server for 30 s"
        )

    def test_a_capture_the_gate_refuses_says_its_code(self, fake_fetcher):
        respond_json(fake_fetcher, LOOKUP, found())
        fake_fetcher.respond(html_response(CAPTURE, "<h1>Gone</h1>", status=404))

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == f"capture {CAPTURE}: http_error: Not Found"

    def test_a_captured_pdf_is_not_a_page(self, fake_fetcher):
        respond_json(fake_fetcher, LOOKUP, found())
        fake_fetcher.respond(
            html_response(
                CAPTURE, "%PDF-1.7", headers={"content-type": "application/pdf"}
            )
        )

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == (
            f"capture {CAPTURE}: unsupported_content_type: PDF, not processed"
        )

    @pytest.mark.parametrize("status", ["302", "-", ""])
    def test_a_capture_of_no_error_status_is_fetched(self, fake_fetcher, status):
        respond_json(fake_fetcher, LOOKUP, found(status=status))
        fake_fetcher.respond(html_response(CAPTURE))

        assert Wayback(fake_fetcher).capture(URL).wayback_url == CAPTURE

    @pytest.mark.parametrize("status", ["404", "503"])
    def test_a_capture_of_an_error_is_not_fetched(self, fake_fetcher, status):
        respond_json(fake_fetcher, LOOKUP, found(status=status))

        with pytest.raises(WaybackUnavailableError) as raised:
            Wayback(fake_fetcher).capture(URL)

        assert raised.value.detail == (
            f"the latest capture, of 2024-07-12T14:51:19Z, archived a {status} status"
        )
        assert fake_fetcher.calls == [LOOKUP]


class TestPoliteness:
    def test_every_request_to_archive_org_waits_3_s_after_the_last(
        self, fake_fetcher, fake_clock
    ):
        respond_json(fake_fetcher, LOOKUP, found())
        fake_fetcher.respond(html_response(CAPTURE))
        wayback = Wayback.politely(fake_fetcher, fake_clock.clock)

        wayback.capture(URL)
        fake_clock.advance(1.0)  # the capture took this long
        wayback.capture(URL)

        assert fake_clock.sleeps == [3.0, 2.0, 3.0]

    def test_a_short_retry_after_holds_back_all_of_archive_org(
        self, fake_fetcher, fake_clock
    ):
        busy = html_response(LOOKUP, "busy", status=503, headers={"retry-after": "10"})
        fake_fetcher.respond_in_turn(
            LOOKUP, busy, html_response(LOOKUP, found().decode())
        )
        fake_fetcher.respond(html_response(CAPTURE))
        wayback = Wayback.politely(fake_fetcher, fake_clock.clock)

        wayback.capture(URL)

        assert fake_clock.sleeps == [10.0, 3.0]
        assert fake_fetcher.calls == [LOOKUP, LOOKUP, CAPTURE]
