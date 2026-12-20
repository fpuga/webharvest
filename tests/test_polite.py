import logging

import pytest

from tests.fakes import FakeClock, FakeFetcher
from tests.helpers import html_response
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import FetchError, Response
from webharvest.polite import PoliteFetcher


pytestmark = pytest.mark.unit

PAGE = "https://example.com/a"
OTHER_PAGE = "https://example.com/b"
OTHER_HOST = "https://other.example/a"


def polite(fetcher: FakeFetcher, clock: FakeClock) -> PoliteFetcher:
    return PoliteFetcher(fetcher, 1.0, clock.clock)


class TestInterval:
    def test_the_first_request_to_a_host_does_not_wait(self, fake_fetcher, fake_clock):
        fake_fetcher.respond(html_response(PAGE))

        response = polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert response.url == PAGE
        assert fake_clock.sleeps == []

    def test_requests_to_one_host_start_the_interval_apart(
        self, fake_fetcher, fake_clock
    ):
        fake_fetcher.site("https://example.com/", {"/a": "<p>A</p>", "/b": "<p>B</p>"})
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.fetch(PAGE)
        fake_clock.advance(0.25)  # the first response took this long
        fetcher.fetch(OTHER_PAGE)

        assert fake_clock.sleeps == [0.75]
        assert fake_fetcher.calls == [PAGE, OTHER_PAGE]

    def test_a_turn_taken_for_another_request_waits_and_counts(
        self, fake_fetcher, fake_clock
    ):
        fake_fetcher.site("https://example.com/", {"/a": "<p>A</p>", "/b": "<p>B</p>"})
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.fetch(PAGE)
        fetcher.take_turn(PAGE)  # a render's navigation, made by the browser
        fetcher.fetch(OTHER_PAGE)

        assert fake_clock.sleeps == [1.0, 1.0]
        assert fake_fetcher.calls == [PAGE, OTHER_PAGE]

    def test_a_request_after_the_interval_does_not_wait(self, fake_fetcher, fake_clock):
        fake_fetcher.site("https://example.com/", {"/a": "<p>A</p>", "/b": "<p>B</p>"})
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.fetch(PAGE)
        fake_clock.advance(1.5)
        fetcher.fetch(OTHER_PAGE)

        assert fake_clock.sleeps == []

    def test_each_host_has_its_own_interval(self, fake_fetcher, fake_clock):
        fake_fetcher.respond(html_response(PAGE))
        fake_fetcher.respond(html_response(OTHER_HOST))
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.fetch(PAGE)
        fetcher.fetch(OTHER_HOST)

        assert fake_clock.sleeps == []

    def test_hosts_that_share_a_turn_wait_for_each_other(
        self, fake_fetcher, fake_clock, caplog
    ):
        fake_fetcher.respond(html_response(PAGE))
        fake_fetcher.respond(html_response(OTHER_HOST))
        fetcher = PoliteFetcher(
            fake_fetcher, 1.0, fake_clock.clock, turn_of=lambda _url: "one turn"
        )

        with caplog.at_level(logging.INFO, logger="webharvest.polite"):
            fetcher.fetch(PAGE)
            fetcher.fetch(OTHER_HOST)

        assert fake_clock.sleeps == [1.0]
        assert caplog.records[0].getMessage() == "waiting 1.0 s for one turn"

    def test_a_failed_request_counts_as_a_start(self, fake_fetcher, fake_clock):
        fake_fetcher.fail(PAGE, Code.CONNECTION_ERROR)
        fake_fetcher.respond(html_response(OTHER_PAGE))
        fetcher = polite(fake_fetcher, fake_clock)

        with pytest.raises(FetchError):
            fetcher.fetch(PAGE)
        fetcher.fetch(OTHER_PAGE)

        assert fake_clock.sleeps == [1.0]

    def test_each_wait_is_logged_at_info(self, fake_fetcher, fake_clock, caplog):
        fake_fetcher.site("https://example.com/", {"/a": "<p>A</p>", "/b": "<p>B</p>"})
        fetcher = polite(fake_fetcher, fake_clock)

        # The module's own logger: caplog's handler goes on it, so the records
        # reach it even after cli.main stopped the package's from propagating.
        with caplog.at_level(logging.INFO, logger="webharvest.polite"):
            fetcher.fetch(PAGE)
            fetcher.fetch(OTHER_PAGE)

        assert [record.getMessage() for record in caplog.records] == [
            "waiting 1.0 s for example.com"
        ]


class TestCrawlDelay:
    @pytest.mark.parametrize(
        ("crawl_delay", "interval"),
        [(4, 4.0), (60, 10.0), (0, 1.0), (None, 1.0)],
        ids=["honoured", "capped at 10 s", "never under 1 s", "none"],
    )
    def test_the_interval_follows_the_crawl_delay(
        self, fake_fetcher, fake_clock, crawl_delay, interval
    ):
        fake_fetcher.site("https://example.com/", {"/a": "<p>A</p>", "/b": "<p>B</p>"})
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.fetch("https://example.com/robots.txt")
        fetcher.honour_crawl_delay("https://example.com/a", crawl_delay)
        fetcher.fetch(PAGE)
        fetcher.fetch(OTHER_PAGE)

        assert fake_clock.sleeps == [interval, interval]

    def test_a_crawl_delay_applies_to_its_host_only(self, fake_fetcher, fake_clock):
        fake_fetcher.respond(html_response(PAGE))
        fake_fetcher.respond(html_response(OTHER_HOST))
        fake_fetcher.respond(html_response("https://other.example/b"))
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.honour_crawl_delay(PAGE, 5)
        fetcher.fetch(PAGE)
        fetcher.fetch(OTHER_HOST)
        fetcher.fetch("https://other.example/b")

        assert fake_clock.sleeps == [1.0]

    def test_the_longest_crawl_delay_of_a_host_wins(self, fake_fetcher, fake_clock):
        # Two sites on one host, each with its own robots.txt: one per port.
        fake_fetcher.site("https://example.com/", {"/a": "<p>A</p>", "/b": "<p>B</p>"})
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.honour_crawl_delay("https://example.com:8443/a", 6)
        fetcher.honour_crawl_delay(PAGE, 2)
        fetcher.fetch(PAGE)
        fetcher.fetch(OTHER_PAGE)

        assert fake_clock.sleeps == [6.0]


DATE = "Fri, 18 Dec 2026 10:00:00 GMT"


def busy(status: int = 429, **headers: str) -> Response:
    """A ``status`` answer to ``PAGE``; ``headers`` with ``_`` for ``-``."""
    return html_response(
        PAGE,
        "<p>Slow down</p>",
        status=status,
        headers={name.replace("_", "-"): value for name, value in headers.items()},
    )


class TestRetry:
    @pytest.mark.parametrize("status", [429, 503])
    def test_a_busy_answer_with_a_short_retry_after_is_retried_once(
        self, fake_fetcher, fake_clock, status
    ):
        fake_fetcher.respond_in_turn(
            PAGE, busy(status, retry_after="20"), html_response(PAGE)
        )

        response = polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert response.status == 200
        assert response.retried_after == 20
        assert fake_fetcher.calls == [PAGE, PAGE]
        assert fake_clock.sleeps == [20]

    def test_a_failed_retry_is_returned_with_its_wait(self, fake_fetcher, fake_clock):
        fake_fetcher.respond_in_turn(PAGE, busy(retry_after="20"))

        response = polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert (response.status, response.retried_after) == (429, 20)
        assert fake_fetcher.calls == [PAGE, PAGE]

    def test_the_wait_holds_back_the_host(self, fake_fetcher, fake_clock):
        fake_fetcher.respond_in_turn(PAGE, busy(retry_after="20"), html_response(PAGE))
        fake_fetcher.respond(html_response(OTHER_PAGE))
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.fetch(PAGE)
        fetcher.fetch(OTHER_PAGE)

        assert fake_clock.sleeps == [20, 1.0]

    @pytest.mark.parametrize(
        "answer",
        [
            busy(retry_after="61"),
            busy(),
            busy(500, retry_after="20"),
            busy(retry_after="soon"),
            busy(503, retry_after="20", cf_mitigated="challenge"),
            busy(503, retry_after="Fri, 18 Dec 2026 10:01:01 GMT", date=DATE),
            busy(retry_after="\u00b2"),
        ],
        ids=[
            "longer than 60 s",
            "no Retry-After",
            "not 429 or 503",
            "not a number or a date",
            "a challenge",
            "a date more than 60 s ahead",
            "a digit that is not ASCII",
        ],
    )
    def test_other_answers_are_not_retried(self, fake_fetcher, fake_clock, answer):
        fake_fetcher.respond(answer)

        response = polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert response is answer
        assert fake_fetcher.calls == [PAGE]

    def test_a_date_counts_from_the_server_date(self, fake_fetcher, fake_clock):
        answer = busy(retry_after="Fri, 18 Dec 2026 10:00:30 GMT", date=DATE)
        fake_fetcher.respond_in_turn(PAGE, answer, html_response(PAGE))

        response = polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert response.retried_after == 30
        assert fake_clock.sleeps == [30]

    def test_a_date_without_a_zone_is_utc(self, fake_fetcher, fake_clock):
        # RFC 5322's "-0000": parsed as a naive date-time.
        answer = busy(retry_after="Fri, 18 Dec 2026 10:00:10 -0000", date=DATE)
        fake_fetcher.respond_in_turn(PAGE, answer, html_response(PAGE))

        response = polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert response.retried_after == 10

    def test_a_past_date_is_retried_after_the_interval_only(
        self, fake_fetcher, fake_clock
    ):
        # No Date header: the date counts from webharvest's own clock.
        answer = busy(503, retry_after="Wed, 21 Oct 2015 07:28:00 GMT")
        fake_fetcher.respond_in_turn(PAGE, answer, html_response(PAGE))

        response = polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert response.retried_after == 1.0
        assert fake_clock.sleeps == [1.0]

    def test_the_retry_carries_the_wait_it_had_not_the_one_asked_for(
        self, fake_fetcher, fake_clock
    ):
        fake_fetcher.respond_in_turn(PAGE, busy(retry_after="5"), html_response(PAGE))
        fetcher = polite(fake_fetcher, fake_clock)

        fetcher.honour_crawl_delay(PAGE, 10)
        response = fetcher.fetch(PAGE)

        assert response.retried_after == 10
        assert fake_clock.sleeps == [10]

    def test_a_retry_without_response_says_it_was_a_retry(
        self, fake_fetcher, fake_clock
    ):
        reset = FetchError(Diagnostic(Code.CONNECTION_ERROR, "reset by peer"))
        fake_fetcher.respond_in_turn(PAGE, busy(retry_after="5"), reset)

        with pytest.raises(FetchError) as caught:
            polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert caught.value.diagnostic == Diagnostic(
            Code.CONNECTION_ERROR, "reset by peer; retried once after 5 s"
        )

    def test_a_failure_without_response_is_never_retried(
        self, fake_fetcher, fake_clock
    ):
        fake_fetcher.fail(PAGE, Code.READ_TIMEOUT)

        with pytest.raises(FetchError):
            polite(fake_fetcher, fake_clock).fetch(PAGE)

        assert fake_fetcher.calls == [PAGE]
