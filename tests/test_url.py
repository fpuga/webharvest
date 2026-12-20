import pytest

from webharvest.url import CaptureUrl, resolve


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
        ("url", "resolved"),
        [
            (
                "images/a.png",
                "https://web.archive.org/web/20220819115703id_/https://www.apexsql.com/images/a.png",
            ),
            ("../a.png", "https://web.archive.org/web/20220819115703id_/https://a.png"),
        ],
    )
    def test_keeps_empty_path_segments(self, url, resolved):
        # A Wayback path embeds the archived URL; urllib's urljoin drops its "//".
        assert resolve(WAYBACK, url) == resolved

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
