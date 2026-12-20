"""``ChromeRenderer`` driving the local Chrome against local servers.

Skipped, with a reason, where no Chrome is found (``docs/contributors/testing.md``).
One renderer serves the module: Playwright's synchronous API refuses a second
instance in a thread while one runs.
"""

import time
from collections.abc import Iterator

import pytest
from pytest_httpserver import HTTPServer

from tests.helpers import unanswered_connect_server
from webharvest.chrome import ChromeRenderer, find_chrome
from webharvest.diagnostics import Code
from webharvest.fetch import USER_AGENT
from webharvest.render import RenderError


CHROME = find_chrome()
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(CHROME is None, reason="no Chrome or Chromium found"),
]

TIMEOUT_S = 2.0
SETTLE_S = 1.0
HTML = {"content_type": "text/html; charset=utf-8"}
WRITES_LATER = """<html><body><main id="out"></main><script>
setTimeout(() => {
  document.getElementById("out").textContent = "Rendered by " + navigator.userAgent;
}, 200);
</script></body></html>"""


@pytest.fixture(scope="module")
def renderer() -> Iterator[ChromeRenderer]:
    assert CHROME is not None
    with ChromeRenderer(
        CHROME, monotonic=time.monotonic, timeout=TIMEOUT_S, settle=SETTLE_S
    ) as renderer:
        yield renderer


def test_the_dom_after_the_scripts_ran(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    httpserver.expect_request("/app").respond_with_data(WRITES_LATER, **HTML)

    rendered = renderer.render(httpserver.url_for("/app"))

    assert f"Rendered by {USER_AGENT}" in rendered.html
    assert rendered.http_status == 200
    assert rendered.headers["content-type"] == "text/html; charset=utf-8"


def test_a_quiet_page_ends_its_wait_on_an_idle_network(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    httpserver.expect_request("/").respond_with_data("<p>Static</p>", **HTML)

    assert renderer.render(httpserver.url_for("/")).waited_for == "network idle"


def test_a_page_that_never_goes_quiet_is_taken_after_the_settling_limit(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    polling = "<p>Loaded</p><script>setInterval(() => fetch('/ping'), 100)</script>"
    httpserver.expect_request("/busy").respond_with_data(polling, **HTML)
    httpserver.expect_request("/ping").respond_with_data("pong")

    rendered = renderer.render(httpserver.url_for("/busy"))

    assert "Loaded" in rendered.html
    assert rendered.waited_for == "network still busy 1 s after load"


def test_a_redirect_ends_at_the_final_url(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    httpserver.expect_request("/old").respond_with_data(
        "", status=302, headers={"Location": "/new"}
    )
    httpserver.expect_request("/new").respond_with_data("<p>New</p>", **HTML)

    rendered = renderer.render(httpserver.url_for("/old"))

    assert rendered.final_url == httpserver.url_for("/new")


def test_an_error_status_is_rendered_for_the_gate(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    httpserver.expect_request("/gone").respond_with_data(
        "<h1>Not found</h1>", status=404, **HTML
    )

    assert renderer.render(httpserver.url_for("/gone")).http_status == 404


def test_an_empty_error_status_is_rendered_without_a_dom(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    httpserver.expect_request("/empty").respond_with_data("", status=404)

    rendered = renderer.render(httpserver.url_for("/empty"))

    assert (rendered.http_status, rendered.html) == (404, "")


def test_an_unresolvable_host_is_a_dns_error(renderer: ChromeRenderer):
    with pytest.raises(RenderError) as raised:
        renderer.render("http://webharvest-test.invalid/")

    assert raised.value.diagnostic.code is Code.DNS_ERROR
    assert raised.value.diagnostic.detail.startswith("net::ERR_NAME_NOT_RESOLVED")


def test_a_page_that_does_not_load_in_time_is_a_render_error(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    with unanswered_connect_server() as never:
        page = f"<p>Text</p><img src='{never}image.png'>"
        httpserver.expect_request("/slow").respond_with_data(page, **HTML)

        with pytest.raises(RenderError) as raised:
            renderer.render(httpserver.url_for("/slow"))

    assert raised.value.diagnostic.code is Code.RENDER_ERROR
    assert raised.value.diagnostic.detail == "the page did not load within 2 s"


def test_a_navigation_without_a_response_is_a_render_error(renderer: ChromeRenderer):
    with pytest.raises(RenderError) as raised:
        renderer.render("about:blank")

    assert raised.value.diagnostic.code is Code.RENDER_ERROR
    assert raised.value.diagnostic.detail == "the page gave no response"


def test_a_navigation_the_page_starts_after_load_is_stopped(
    httpserver: HTTPServer, renderer: ChromeRenderer
):
    with unanswered_connect_server() as never:
        leaves = (
            f"<p>Leaving</p><script>onload = () => location.href = '{never}'</script>"
        )
        httpserver.expect_request("/leaves").respond_with_data(leaves, **HTML)
        started = time.monotonic()

        rendered = renderer.render(httpserver.url_for("/leaves"))

    assert time.monotonic() - started < TIMEOUT_S + SETTLE_S
    assert "<p>Leaving</p>" in rendered.html
    assert rendered.final_url == httpserver.url_for("/leaves")
