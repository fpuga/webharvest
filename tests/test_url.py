import pytest

from webharvest.url import CaptureUrl, normalise, resolve


pytestmark = pytest.mark.unit

WAYBACK = "https://web.archive.org/web/20220819115703id_/https://www.apexsql.com/sql-tools-diff.aspx"
RFC_BASE = "http://a/b/c/d;p?q"


class TestCaptureUrl:
    def test_reads_the_moment_the_flag_and_the_archived_url(self):
        assert CaptureUrl.parse(WAYBACK) == CaptureUrl(
            "20220819115703", "id_", "https://www.apexsql.com/sql-tools-diff.aspx"
        )

    def test_a_capture_without_a_flag_has_an_empty_one(self):
        capture = CaptureUrl.parse("http://web.archive.org/web/2024/http://a.org/")

        assert capture == CaptureUrl("2024", "", "http://a.org/")

    def test_is_written_back_over_https(self):
        capture = CaptureUrl.parse("http://web.archive.org/web/2024im_/http://a.org/")

        assert str(capture) == "https://web.archive.org/web/2024im_/http://a.org/"

    @pytest.mark.parametrize(
        "url",
        [
            "https://web.archive.org/web/*/example.com",
            "https://web.archive.org/web/2024/example.com",
            "https://example.com/web/2024/https://a.org/",
        ],
        ids=["a search", "an archived URL without a scheme", "another host"],
    )
    def test_any_other_url_is_none(self, url):
        assert CaptureUrl.parse(url) is None


class TestResolve:
    @pytest.mark.parametrize(
        ("url", "resolved"),
        [
            # RFC 3986, §5.4.1 (normal examples) and §5.4.2 (abnormal ones).
            ("g:h", "g:h"),
            ("g", "http://a/b/c/g"),
            ("./g", "http://a/b/c/g"),
            ("g/", "http://a/b/c/g/"),
            ("/g", "http://a/g"),
            ("//g", "http://g"),
            ("?y", "http://a/b/c/d;p?y"),
            ("g?y", "http://a/b/c/g?y"),
            ("#s", "http://a/b/c/d;p?q#s"),
            ("g#s", "http://a/b/c/g#s"),
            ("g?y#s", "http://a/b/c/g?y#s"),
            (";x", "http://a/b/c/;x"),
            ("g;x?y#s", "http://a/b/c/g;x?y#s"),
            ("", "http://a/b/c/d;p?q"),
            (".", "http://a/b/c/"),
            ("./", "http://a/b/c/"),
            ("..", "http://a/b/"),
            ("../g", "http://a/b/g"),
            ("../..", "http://a/"),
            ("../../g", "http://a/g"),
            ("../../../g", "http://a/g"),
            ("/./g", "http://a/g"),
            ("/../g", "http://a/g"),
            ("g.", "http://a/b/c/g."),
            ("..g", "http://a/b/c/..g"),
            ("./../g", "http://a/b/g"),
            ("./g/.", "http://a/b/c/g/"),
            ("g/./h", "http://a/b/c/g/h"),
            ("g/../h", "http://a/b/c/h"),
            ("g;x=1/../y", "http://a/b/c/y"),
            ("g?y/./x", "http://a/b/c/g?y/./x"),
            ("g#s/../x", "http://a/b/c/g#s/../x"),
        ],
    )
    def test_resolves_as_rfc_3986_does(self, url, resolved):
        assert resolve(RFC_BASE, url) == resolved

    @pytest.mark.parametrize(
        ("base", "url", "resolved"),
        [
            ("http://a/b//c/d", "g", "http://a/b//c/g"),
            ("http://a/b//c/d", "../g", "http://a/b//g"),
        ],
    )
    def test_keeps_empty_path_segments(self, base, url, resolved):
        # urllib's urljoin and httpx drop them.
        assert resolve(base, url) == resolved

    @pytest.mark.parametrize(
        ("url", "resolved"),
        [
            ("#", "http://a/b/c/d;p?q#"),
            ("?", "http://a/b/c/d;p?"),
            ("g?#", "http://a/b/c/g?#"),
        ],
    )
    def test_keeps_an_empty_query_or_fragment(self, url, resolved):
        assert resolve(RFC_BASE, url) == resolved

    def test_a_base_without_path_resolves_from_the_root(self):
        # RFC 3986, §5.2.3: a base with an authority and an empty path.
        assert resolve("https://example.com", "a/b") == "https://example.com/a/b"

    def test_an_absolute_url_is_kept_as_it_is(self):
        assert resolve(RFC_BASE, "https://x.org/a/../b") == "https://x.org/a/../b"


class TestWaybackCapture:
    """A relative URL in a page served from the Wayback Machine stays in the archive."""

    @pytest.mark.parametrize(
        ("url", "resolved"),
        [
            ("images/a.png", "https://www.apexsql.com/images/a.png"),
            ("../a.png", "https://www.apexsql.com/a.png"),
            ("/support/", "https://www.apexsql.com/support/"),
            ("?tab=2", "https://www.apexsql.com/sql-tools-diff.aspx?tab=2"),
            ("#features", "https://www.apexsql.com/sql-tools-diff.aspx#features"),
        ],
        ids=["relative", "dot segments", "root-relative", "query", "fragment"],
    )
    def test_resolves_against_the_archived_url_inside_the_capture(self, url, resolved):
        prefix = "https://web.archive.org/web/20220819115703id_/"

        assert resolve(WAYBACK, url) == prefix + resolved

    @pytest.mark.parametrize(
        "url",
        ["https://www.apexsql.com/a.png", "//cdn.apexsql.com/a.png"],
        ids=["absolute", "protocol-relative"],
    )
    def test_a_url_with_a_host_is_left_to_rfc_3986(self, url):
        assert resolve(WAYBACK, url) == resolve("https://web.archive.org/", url)

    def test_keeps_the_captures_moment_and_flag(self):
        base = "https://web.archive.org/web/2024im_/http://example.com/a/b"

        assert resolve(base, "/c") == (
            "https://web.archive.org/web/2024im_/http://example.com/c"
        )

    def test_a_wayback_page_that_is_no_capture_resolves_as_any_page(self):
        base = "https://web.archive.org/web/*/example.com"

        assert resolve(base, "/about") == "https://web.archive.org/about"


class TestNormalise:
    """RFC 3986 §6.2.2: only what cannot change the resource (ticket 19, decision 2)."""

    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            ("https://a.org/docs/#install", "https://a.org/docs/"),
            ("https://a.org/docs/#", "https://a.org/docs/"),
            ("HTTPS://Docs.A.ORG/Guide/", "https://docs.a.org/Guide/"),
            ("https://a.org:443/x", "https://a.org/x"),
            ("http://a.org:80/x", "http://a.org/x"),
            ("https://a.org", "https://a.org/"),
            ("https://a.org/caf%c3%a9", "https://a.org/caf%C3%A9"),
            ("https://a.org/x?q=%2f", "https://a.org/x?q=%2F"),
        ],
        ids=[
            "the fragment",
            "an empty fragment",
            "the case of scheme and host",
            "https's default port",
            "http's default port",
            "an empty path",
            "percent-escapes in the path",
            "percent-escapes in the query",
        ],
    )
    def test_normalises(self, url, expected):
        assert normalise(url) == expected

    @pytest.mark.parametrize(
        "url",
        [
            "https://a.org/docs/",
            "https://a.org/docs",
            "https://a.org/docs/index.html",
            "https://a.org/search?b=2&a=1",
            "https://a.org/search?",
            "http://a.org:8080/x",
            "https://a.org:80/x",
            "https://User:Pass@a.org/x",
            "https://[::1]:8443/x",
        ],
        ids=[
            "a trailing slash",
            "no trailing slash",
            "an index file",
            "the query as written",
            "an empty query",
            "another port",
            "http's port under https",
            "the user information",
            "an IPv6 host",
        ],
    )
    def test_keeps_what_may_name_another_resource(self, url):
        assert normalise(url) == url

    def test_lower_cases_the_host_but_not_the_user_information(self):
        assert normalise("https://User@A.ORG:443/") == "https://User@a.org/"
