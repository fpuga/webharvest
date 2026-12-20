import dataclasses

import pytest

from tests.fakes import FakeFetcher
from tests.helpers import challenge_response, http_response, text_response
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import FetchError
from webharvest.robots import Permission, Robots


pytestmark = pytest.mark.unit

ROBOTS = "https://example.com/robots.txt"
RULES = b"""\
User-agent: *
Disallow: /private/
Crawl-delay: 4
"""


def serve(fetcher: FakeFetcher, body: bytes, url: str = ROBOTS) -> None:
    fetcher.respond(text_response(url, body))


class TestRules:
    def test_a_disallowed_url_is_refused(self, fake_fetcher):
        serve(fake_fetcher, RULES)

        permission = Robots(fake_fetcher).allows("https://example.com/private/a")

        assert not permission.allowed
        assert permission.refusal == Diagnostic(
            Code.ROBOTS_DISALLOWED, f"disallowed by {ROBOTS}"
        )

    def test_any_other_url_is_allowed(self, fake_fetcher):
        serve(fake_fetcher, RULES)

        permission = Robots(fake_fetcher).allows("https://example.com/public?q=1")

        assert permission == Permission(refusal=None, crawl_delay=4)
        assert permission.allowed

    def test_a_group_for_webharvest_applies(self, fake_fetcher):
        serve(fake_fetcher, b"User-agent: webharvest\nDisallow: /\n")

        assert not Robots(fake_fetcher).allows("https://example.com/a").allowed

    def test_a_group_for_another_crawler_does_not(self, fake_fetcher):
        serve(fake_fetcher, b"User-agent: Googlebot\nDisallow: /\nCrawl-delay: 9\n")

        assert Robots(fake_fetcher).allows("https://example.com/a") == Permission()

    def test_a_byte_order_mark_does_not_hide_the_first_group(self, fake_fetcher):
        serve(fake_fetcher, b"\xef\xbb\xbfUser-agent: *\nDisallow: /\n")

        assert not Robots(fake_fetcher).allows("https://example.com/a").allowed


class TestCache:
    def test_robots_txt_is_fetched_once_per_host(self, fake_fetcher):
        serve(fake_fetcher, RULES)
        robots = Robots(fake_fetcher)

        robots.allows("https://example.com/a")
        robots.allows("https://example.com/private/b")

        assert fake_fetcher.calls == [ROBOTS]

    def test_each_scheme_host_and_port_has_its_own(self, fake_fetcher):
        urls = (
            "http://example.com/robots.txt",
            "https://docs.example.com/robots.txt",
            "https://example.com:8443/robots.txt",
        )
        for url in urls:
            serve(fake_fetcher, b"", url)
        robots = Robots(fake_fetcher)

        robots.allows("http://example.com/a")
        robots.allows("https://docs.example.com/a")
        robots.allows("https://example.com:8443/a")

        assert fake_fetcher.calls == list(urls)


class TestUnavailable:
    @pytest.mark.parametrize("status", [401, 403, 404, 410])
    def test_a_client_error_allows_everything(self, fake_fetcher, status):
        # RFC 9309 §2.3.1.3: "unavailable", so no rules apply.
        fake_fetcher.respond(http_response(ROBOTS, b"Disallow: /", status=status))

        assert Robots(fake_fetcher).allows("https://example.com/a") == Permission()

    def test_a_server_error_disallows_everything(self, fake_fetcher):
        # RFC 9309 §2.3.1.4: "unreachable", so the whole site is disallowed.
        fake_fetcher.respond(http_response(ROBOTS, b"", status=503))

        permission = Robots(fake_fetcher).allows("https://example.com/a")

        assert permission.refusal == Diagnostic(
            Code.ROBOTS_DISALLOWED,
            f"{ROBOTS} answered 503 Service Unavailable,"
            " which disallows the whole site until it answers",
        )

    def test_a_server_error_after_a_retry_says_so(self, fake_fetcher):
        fake_fetcher.respond(
            dataclasses.replace(
                http_response(ROBOTS, b"", status=503), retried_after=5.0
            )
        )

        permission = Robots(fake_fetcher).allows("https://example.com/a")

        assert permission.refusal
        assert permission.refusal.detail.endswith("; retried once after 5 s")

    def test_a_fetch_without_response_fails_every_page_of_the_host(self, fake_fetcher):
        fake_fetcher.fail(ROBOTS, Code.DNS_ERROR, "Name or service not known")
        robots = Robots(fake_fetcher)

        raised = []
        for path in ("a", "b"):
            with pytest.raises(FetchError) as caught:
                robots.allows(f"https://example.com/{path}")
            assert caught.value.diagnostic == Diagnostic(
                Code.DNS_ERROR, "robots.txt: Name or service not known"
            )
            raised.append(caught.value)
        assert fake_fetcher.calls == [ROBOTS]
        assert raised[0] is not raised[1]  # a fresh exception for each page

    @pytest.mark.parametrize("vendor", ["cloudflare", "aws-waf"])
    def test_a_challenge_fails_every_page_whatever_its_status(
        self, fake_fetcher, vendor
    ):
        # Cloudflare answers 403, AWS WAF 202: neither is read as rules.
        fake_fetcher.respond(challenge_response(ROBOTS, vendor))
        robots = Robots(fake_fetcher)

        for path in ("a", "b"):
            with pytest.raises(FetchError) as caught:
                robots.allows(f"https://example.com/{path}")
            assert caught.value.diagnostic.code is Code.CHALLENGE
            assert caught.value.diagnostic.detail.startswith("robots.txt: ")
        assert fake_fetcher.calls == [ROBOTS]

    def test_a_challenge_on_a_server_error_is_not_robots_disallowed(self, fake_fetcher):
        fake_fetcher.respond(
            http_response(
                ROBOTS, b"", status=503, headers={"cf-mitigated": "challenge"}
            )
        )

        with pytest.raises(FetchError) as caught:
            Robots(fake_fetcher).allows("https://example.com/a")

        assert caught.value.diagnostic == Diagnostic(
            Code.CHALLENGE, "robots.txt: Cloudflare (cf-mitigated: challenge)"
        )


class TestSitemaps:
    def test_are_the_sitemap_lines_in_order(self, fake_fetcher):
        serve(
            fake_fetcher,
            b"Sitemap: https://example.com/b.xml\nUser-agent: *\nDisallow:\n"
            b"Sitemap: https://cdn.example.com/a.xml\n",
        )

        assert Robots(fake_fetcher).sitemaps("https://example.com/docs/") == (
            "https://example.com/b.xml",
            "https://cdn.example.com/a.xml",
        )

    def test_none_without_sitemap_lines(self, fake_fetcher):
        serve(fake_fetcher, RULES)

        assert Robots(fake_fetcher).sitemaps("https://example.com/") == ()

    def test_none_when_robots_txt_cannot_be_read(self, fake_fetcher):
        fake_fetcher.fail(ROBOTS, Code.DNS_ERROR)

        assert Robots(fake_fetcher).sitemaps("https://example.com/") == ()
