import sys
import time
from collections.abc import Iterator

import pytest
from pytest_httpserver import HTTPServer
from werkzeug import Request, Response as WerkzeugResponse

from tests.helpers import closed_port_url, hanging_up_server, unanswered_connect_server
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import FetchError, HttpxFetcher


pytestmark = pytest.mark.integration


@pytest.fixture
def fetcher() -> Iterator[HttpxFetcher]:
    with HttpxFetcher() as fetcher:
        yield fetcher


def test_fetch_returns_what_the_server_answered(
    httpserver: HTTPServer, fetcher: HttpxFetcher
):
    httpserver.expect_request("/page").respond_with_data(
        "<p>Hello</p>", content_type="text/html; charset=utf-8"
    )
    url = httpserver.url_for("/page")

    response = fetcher.fetch(url)

    assert response.url == url
    assert response.final_url == url
    assert response.status == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.body == b"<p>Hello</p>"


def test_fetch_follows_redirects_to_the_final_url(
    httpserver: HTTPServer, fetcher: HttpxFetcher
):
    # pgmig (ticket 03): links must resolve against the URL after the redirect.
    httpserver.expect_request("/").respond_with_data(
        "", status=302, headers={"Location": "/en/latest/"}
    )
    httpserver.expect_request("/en/latest/").respond_with_data("<p>Docs</p>")

    response = fetcher.fetch(httpserver.url_for("/"))

    assert response.url == httpserver.url_for("/")
    assert response.final_url == httpserver.url_for("/en/latest/")
    assert response.status == 200


def test_an_error_status_is_a_response(httpserver: HTTPServer, fetcher: HttpxFetcher):
    httpserver.expect_request("/missing").respond_with_data(
        "<h1>Oops, we could not find that web page!</h1>", status=404
    )

    response = fetcher.fetch(httpserver.url_for("/missing"))

    assert response.status == 404
    assert response.body == b"<h1>Oops, we could not find that web page!</h1>"


def test_header_names_are_in_lower_case(httpserver: HTTPServer, fetcher: HttpxFetcher):
    httpserver.expect_request("/").respond_with_data(
        "", status=202, headers={"X-Amzn-Waf-Action": "challenge"}
    )

    response = fetcher.fetch(httpserver.url_for("/"))

    assert response.headers["x-amzn-waf-action"] == "challenge"


def test_fetch_presents_itself_as_a_browser(
    httpserver: HTTPServer, fetcher: HttpxFetcher
):
    httpserver.expect_request("/").respond_with_data("<p>Hi</p>")

    fetcher.fetch(httpserver.url_for("/"))

    request, _ = httpserver.log[0]
    assert request.headers["User-Agent"].startswith("Mozilla/5.0 (")
    assert "httpx" not in request.headers["User-Agent"]
    assert request.headers["Accept"].startswith("text/html")


def test_an_unresolvable_host_is_a_dns_error(fetcher: HttpxFetcher):
    # .invalid never resolves (RFC 6761); offline is unverified, see testing.md.
    with pytest.raises(FetchError) as caught:
        fetcher.fetch("https://webharvest-test.invalid/")

    assert caught.value.diagnostic.code == Code.DNS_ERROR
    assert caught.value.diagnostic.detail


def test_a_server_that_hangs_up_is_a_connection_error(fetcher: HttpxFetcher):
    with hanging_up_server() as url, pytest.raises(FetchError) as caught:
        fetcher.fetch(url)

    assert caught.value.diagnostic == Diagnostic(
        Code.CONNECTION_ERROR, "Server disconnected without sending a response."
    )


@pytest.mark.skipif(
    sys.platform != "linux", reason="relies on Linux dropping SYNs past the backlog"
)
def test_a_connection_that_is_never_accepted_is_a_connect_timeout():
    with (
        unanswered_connect_server() as url,
        HttpxFetcher(connect_timeout=0.2) as fetcher,
        pytest.raises(FetchError) as caught,
    ):
        fetcher.fetch(url)

    assert caught.value.diagnostic == Diagnostic(
        Code.CONNECT_TIMEOUT, "no connection within 0.2 s"
    )


def test_a_server_slower_than_the_read_timeout_is_a_read_timeout(
    httpserver: HTTPServer,
):
    def slow(_request: Request) -> WerkzeugResponse:
        time.sleep(0.5)
        return WerkzeugResponse("<p>Too late</p>")

    httpserver.expect_request("/slow").respond_with_handler(slow)

    with HttpxFetcher(read_timeout=0.1) as fetcher, pytest.raises(FetchError) as caught:
        fetcher.fetch(httpserver.url_for("/slow"))

    assert caught.value.diagnostic == Diagnostic(
        Code.READ_TIMEOUT, "no data from the server for 0.1 s"
    )


def test_a_failed_tls_handshake_is_a_tls_error(
    httpserver: HTTPServer, fetcher: HttpxFetcher
):
    # The server speaks plain HTTP, so the TLS handshake cannot succeed.
    https_url = httpserver.url_for("/").replace("http://", "https://", 1)

    with pytest.raises(FetchError) as caught:
        fetcher.fetch(https_url)

    assert caught.value.diagnostic.code == Code.TLS_ERROR
    assert "SSL" in caught.value.diagnostic.detail


def test_a_refused_connection_is_a_connection_error(fetcher: HttpxFetcher):
    with pytest.raises(FetchError) as caught:
        fetcher.fetch(closed_port_url())

    assert caught.value.diagnostic.code == Code.CONNECTION_ERROR
    assert "refused" in caught.value.diagnostic.detail


def test_a_redirect_loop_is_a_connection_error(
    httpserver: HTTPServer, fetcher: HttpxFetcher
):
    httpserver.expect_request("/loop").respond_with_data(
        "", status=302, headers={"Location": "/loop"}
    )

    with pytest.raises(FetchError) as caught:
        fetcher.fetch(httpserver.url_for("/loop"))

    assert caught.value.diagnostic == Diagnostic(
        Code.CONNECTION_ERROR, "Exceeded maximum allowed redirects."
    )


def test_fetch_outside_the_with_block_is_refused():
    closed = HttpxFetcher()
    with closed:
        pass

    for fetcher in (HttpxFetcher(), closed):
        with pytest.raises(RuntimeError, match="outside its with block"):
            fetcher.fetch("http://127.0.0.1/")


def dripping(chunks: int, every_s: float) -> WerkzeugResponse:
    """A response whose body arrives one byte every ``every_s`` seconds."""

    def body() -> Iterator[bytes]:
        for _ in range(chunks):
            time.sleep(every_s)
            yield b"x"

    return WerkzeugResponse(body(), content_type="text/plain")


def test_a_body_slower_than_the_deadline_is_a_read_timeout(httpserver: HTTPServer):
    # Each byte comes well within the per-read timeout; the whole body does not.
    httpserver.expect_request("/drip").respond_with_handler(
        lambda _request: dripping(chunks=40, every_s=0.05)
    )

    with HttpxFetcher(deadline=0.3) as fetcher, pytest.raises(FetchError) as caught:
        fetcher.fetch(httpserver.url_for("/drip"))

    assert caught.value.diagnostic == Diagnostic(
        Code.READ_TIMEOUT, "response not complete within 0.3 s"
    )


def test_a_body_streamed_within_the_deadline_is_complete(httpserver: HTTPServer):
    httpserver.expect_request("/drip").respond_with_handler(
        lambda _request: dripping(chunks=3, every_s=0.01)
    )

    with HttpxFetcher(deadline=5) as fetcher:
        response = fetcher.fetch(httpserver.url_for("/drip"))

    assert response.body == b"xxx"
