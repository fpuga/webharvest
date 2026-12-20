import pytest

from webharvest.discover import (
    DiscoveredUrl,
    SitemapError,
    SitemapUrls,
    links,
    sitemap_urls,
)
from webharvest.dom import parse
from webharvest.manifest import Origin


pytestmark = pytest.mark.unit

PAGE = "https://docs.a.org/guide/intro.html"


def _links(body: str, url: str = PAGE) -> tuple[DiscoveredUrl, ...]:
    return links(parse(f"<html><body>{body}</body></html>", url))


class TestLinks:
    def test_a_link_resolves_against_the_page(self):
        assert _links("<a href='setup.html'>Setup</a>") == (
            DiscoveredUrl("https://docs.a.org/guide/setup.html", Origin.LINK),
        )

    def test_a_link_resolves_against_the_base_element(self):
        found = links(
            parse(
                "<html><head><base href='https://docs.a.org/v2/'></head>"
                "<body><a href='setup.html'>Setup</a></body></html>",
                PAGE,
            )
        )

        assert found == (
            DiscoveredUrl("https://docs.a.org/v2/setup.html", Origin.LINK),
        )

    def test_links_keep_their_document_order(self):
        found = _links("<a href='/b'>B</a><p><a href='/a'>A</a></p><a href='/c'>C</a>")

        assert [each.url for each in found] == [
            "https://docs.a.org/b",
            "https://docs.a.org/a",
            "https://docs.a.org/c",
        ]

    def test_frames_and_iframes_come_before_the_links(self):
        found = _links(
            "<a href='/link'>Link</a><iframe src='nav.html'></iframe>"
            "<frameset><frame src='toc.html'></frameset>"
        )

        assert found == (
            DiscoveredUrl("https://docs.a.org/guide/nav.html", Origin.IFRAME),
            DiscoveredUrl("https://docs.a.org/guide/toc.html", Origin.IFRAME),
            DiscoveredUrl("https://docs.a.org/link", Origin.LINK),
        )

    def test_a_frameset_page_gives_its_frames(self):
        found = links(
            parse(
                "<html><frameset><frame src='nav.html'><frame src='main.html'>"
                "</frameset></html>",
                PAGE,
            )
        )

        assert [each.url for each in found] == [
            "https://docs.a.org/guide/nav.html",
            "https://docs.a.org/guide/main.html",
        ]

    def test_resolves_as_rfc_3986_keeping_empty_segments(self):
        found = _links("<a href='/web/2024/https://b.org/x'>Archived</a>")

        assert found[0].url == "https://docs.a.org/web/2024/https://b.org/x"

    def test_the_whitespace_around_an_href_is_ignored(self):
        assert _links("<a href='\n  setup.html  '>Setup</a>")[0].url == (
            "https://docs.a.org/guide/setup.html"
        )

    @pytest.mark.parametrize(
        "href",
        [
            "mailto:docs@a.org",
            "javascript:void(0)",
            "tel:+34000",
            "data:text/html,<p>x</p>",
            "ftp://a.org/file",
            "http://[broken/",
        ],
        ids=["mailto", "javascript", "tel", "data", "ftp", "unparsable"],
    )
    def test_only_http_and_https_urls_are_discovered(self, href):
        assert _links(f"<a href='{href}'>X</a>") == ()

    def test_elements_without_a_url_are_ignored(self):
        assert _links("<a name='top'>Top</a><iframe></iframe><a href=''>Self</a>") == (
            DiscoveredUrl(PAGE, Origin.LINK),
        )

    def test_the_urls_are_as_resolved_not_normalised(self):
        found = _links("<a href='HTTPS://Docs.A.org/x#part'>X</a>")

        assert found[0].url == "HTTPS://Docs.A.org/x#part"


URLSET = b"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://a.org/docs/</loc><lastmod>2026-01-01</lastmod></url>
  <url><loc>
    https://a.org/docs/install.html
  </loc></url>
  <url><lastmod>2026-01-01</lastmod></url>
</urlset>
"""

INDEX = b"""<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://a.org/docs/sitemap.xml</loc></sitemap>
  <sitemap><loc>https://a.org/blog/sitemap.xml</loc></sitemap>
</sitemapindex>
"""


class TestSitemap:
    def test_a_urlset_lists_pages(self):
        assert sitemap_urls(URLSET) == SitemapUrls(
            pages=("https://a.org/docs/", "https://a.org/docs/install.html"),
            sitemaps=(),
        )

    def test_an_index_lists_sitemaps(self):
        assert sitemap_urls(INDEX) == SitemapUrls(
            pages=(),
            sitemaps=(
                "https://a.org/docs/sitemap.xml",
                "https://a.org/blog/sitemap.xml",
            ),
        )

    def test_a_sitemap_without_its_namespace_is_read_too(self):
        body = b"<urlset><url><loc>https://a.org/x</loc></url></urlset>"

        assert sitemap_urls(body).pages == ("https://a.org/x",)

    @pytest.mark.parametrize(
        ("body", "reason"),
        [
            (b"<html><body>Not found</body>", "not XML"),
            (b"<rss><channel/></rss>", "not a sitemap: <rss>"),
            (b"", "not XML"),
        ],
        ids=["an HTML page", "another XML document", "an empty body"],
    )
    def test_anything_else_is_an_error(self, body, reason):
        with pytest.raises(SitemapError, match=reason):
            sitemap_urls(body)

    def test_an_entity_is_not_expanded_from_outside(self):
        body = (
            b'<?xml version="1.0"?><!DOCTYPE urlset [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
            b"<urlset><url><loc>https://a.org/&x;</loc></url></urlset>"
        )

        with pytest.raises(SitemapError, match="not XML"):
            sitemap_urls(body)
