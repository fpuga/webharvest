"""The fakes' own promises, which the tests of the slices that use them rely on."""

import re

import pytest

from bench.model import Page
from tests.fakes import (
    EchoSubject,
    FakeClock,
    FakeConverter,
    FakeFetcher,
    FakeImageSink,
    FakeRenderer,
)
from tests.helpers import html_response, http_response
from webharvest.convert import ConversionError
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import FetchError
from webharvest.images import ImageDownloadError
from webharvest.render import Rendered, RenderError


pytestmark = pytest.mark.unit


def test_the_fake_fetcher_returns_the_programmed_response(fake_fetcher: FakeFetcher):
    response = html_response("https://example.org/", "<p>Hi</p>")
    fake_fetcher.respond(response)

    assert fake_fetcher.fetch("https://example.org/") is response
    assert fake_fetcher.calls == ["https://example.org/"]


def test_the_fake_fetcher_interrupts_on_the_programmed_url(fake_fetcher: FakeFetcher):
    fake_fetcher.interrupt("https://example.org/")

    with pytest.raises(KeyboardInterrupt):
        fake_fetcher.fetch("https://example.org/")
    assert fake_fetcher.calls == ["https://example.org/"]


def test_an_unprogrammed_url_fails_the_test(fake_fetcher: FakeFetcher):
    with pytest.raises(
        pytest.fail.Exception, match=re.escape("https://example.org/other")
    ):
        fake_fetcher.fetch("https://example.org/other")


def test_the_fake_fetcher_raises_the_programmed_failure(fake_fetcher: FakeFetcher):
    fake_fetcher.fail(
        "https://gone.example/", Code.DNS_ERROR, "Name or service not known"
    )

    with pytest.raises(FetchError) as caught:
        fake_fetcher.fetch("https://gone.example/")

    assert caught.value.diagnostic == Diagnostic(
        Code.DNS_ERROR, "Name or service not known"
    )


def test_a_fake_site_serves_its_pages_and_has_no_robots_or_sitemap(
    fake_fetcher: FakeFetcher,
):
    fake_fetcher.site(
        "https://docs.example/", {"": "<p>Home</p>", "guide/": "<p>Guide</p>"}
    )

    assert fake_fetcher.fetch("https://docs.example/").body == b"<p>Home</p>"
    assert fake_fetcher.fetch("https://docs.example/guide/").status == 200
    assert fake_fetcher.fetch("https://docs.example/robots.txt").status == 404
    assert fake_fetcher.fetch("https://docs.example/sitemap.xml").status == 404


def test_a_fake_site_under_a_path_keeps_robots_and_sitemap_at_the_host_root(
    fake_fetcher: FakeFetcher,
):
    robots = http_response(
        "https://docs.example/robots.txt",
        b"User-agent: *\nDisallow: /private/",
        headers={"content-type": "text/plain"},
    )

    fake_fetcher.site(
        "https://docs.example/en/", {"": "<p>Home</p>", "/robots.txt": robots}
    )

    assert fake_fetcher.fetch("https://docs.example/en/").body == b"<p>Home</p>"
    assert fake_fetcher.fetch("https://docs.example/robots.txt") is robots
    assert fake_fetcher.fetch("https://docs.example/sitemap.xml").status == 404


def test_the_fake_converter_raises_once_told_to_fail(fake_converter: FakeConverter):
    fake_converter.fail("too deep")

    with pytest.raises(ConversionError, match="too deep"):
        fake_converter.convert("<p>Hi</p>")
    assert fake_converter.calls == ["<p>Hi</p>"]


def test_the_echo_subject_returns_the_html_it_was_given(echo_subject: EchoSubject):
    page = Page("case", "https://example.org/", "<p>Hi</p>")

    assert echo_subject.extract(page).markdown == "<p>Hi</p>"
    assert echo_subject.calls == [page]


def test_the_fake_image_sink_returns_the_programmed_src(fake_image_sink: FakeImageSink):
    fake_image_sink.localise_as("https://example.org/a.png", "page.images/01-a.png")

    assert fake_image_sink.localise("https://example.org/a.png", 1) == (
        "page.images/01-a.png"
    )
    assert fake_image_sink.calls == [("https://example.org/a.png", 1)]


def test_the_fake_image_sink_raises_the_programmed_failure(
    fake_image_sink: FakeImageSink,
):
    fake_image_sink.fail("https://example.org/a.png", "HTTP 404 (Not Found)")

    with pytest.raises(ImageDownloadError, match=re.escape("HTTP 404 (Not Found)")):
        fake_image_sink.localise("https://example.org/a.png", 1)


def test_an_unprogrammed_src_fails_the_test(fake_image_sink: FakeImageSink):
    with pytest.raises(
        pytest.fail.Exception, match=re.escape("https://example.org/b.png")
    ):
        fake_image_sink.localise("https://example.org/b.png", 1)


def test_the_fake_clock_advances_by_each_sleep(fake_clock: FakeClock):
    fake_clock.sleep(1.5)
    fake_clock.advance(0.25)
    fake_clock.sleep(2)

    assert fake_clock.monotonic() == 3.75
    assert fake_clock.sleeps == [1.5, 2]


def test_the_fake_fetcher_answers_in_turn_and_repeats_the_last(
    fake_fetcher: FakeFetcher,
):
    url = "https://example.org/"
    busy = html_response(url, status=429)
    failure = FetchError(Diagnostic(Code.CONNECTION_ERROR, "reset"))
    fake_fetcher.respond_in_turn(url, busy, failure)

    assert fake_fetcher.fetch(url) is busy
    for _ in range(2):
        with pytest.raises(FetchError) as caught:
            fake_fetcher.fetch(url)
        assert caught.value is failure
    assert fake_fetcher.calls == [url, url, url]


def test_the_fake_renderer_returns_the_programmed_page(fake_renderer: FakeRenderer):
    fake_renderer.renders("https://example.org/", "<p>Hi</p>", status=203)

    assert fake_renderer.render("https://example.org/") == Rendered(
        final_url="https://example.org/",
        http_status=203,
        headers={"content-type": "text/html; charset=utf-8"},
        html="<p>Hi</p>",
        waited_for="network idle",
    )
    assert fake_renderer.calls == ["https://example.org/"]


def test_the_fake_renderer_raises_the_programmed_failure(fake_renderer: FakeRenderer):
    fake_renderer.fail("https://example.org/", Code.RENDER_ERROR, "crashed")

    with pytest.raises(RenderError) as caught:
        fake_renderer.render("https://example.org/")

    assert caught.value.diagnostic == Diagnostic(Code.RENDER_ERROR, "crashed")


def test_an_unrendered_url_fails_the_test(fake_renderer: FakeRenderer):
    with pytest.raises(pytest.fail.Exception, match=re.escape("https://example.org/b")):
        fake_renderer.render("https://example.org/b")
