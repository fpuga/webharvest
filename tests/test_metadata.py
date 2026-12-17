import json

import pytest

from webharvest.dom import parse
from webharvest.main_content import DEFAULT_MAIN_CONTENT, MainContent
from webharvest.metadata import Metadata, iso_date, read_metadata


pytestmark = pytest.mark.unit

URL = "https://example.com/post"
NOTHING = Metadata()


def _page(head: str = "", body: str = "") -> str:
    return f"<html><head>{head}</head><body>{body}</body></html>"


def _read(html: str) -> Metadata:
    return read_metadata(parse(html, URL), DEFAULT_MAIN_CONTENT)


def _json_ld(data: object) -> str:
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


ARTICLE = {
    "@type": "BlogPosting",
    "author": {"@type": "Person", "name": "Ada Lovelace"},
    "datePublished": "2021-09-10T11:16:32Z",
    "dateModified": "2026-06-16T12:00:00Z",
}


class TestJsonLd:
    def test_an_article_node_gives_every_field(self):
        metadata = _read(_page(_json_ld(ARTICLE)))

        assert (metadata.author, metadata.date_published, metadata.date_modified) == (
            "Ada Lovelace",
            "2021-09-10T11:16:32Z",
            "2026-06-16T12:00:00Z",
        )

    def test_a_non_article_node_gives_nothing(self):
        node = {**ARTICLE, "@type": "Organization"}

        assert _read(_page(_json_ld(node))).author is None

    def test_graph_members_and_id_references_are_resolved(self):
        graph = {
            "@graph": [
                {**ARTICLE, "author": [{"@id": "#ada"}, {"@id": "#bob"}]},
                {"@id": "#ada", "@type": "Person", "name": "Ada Lovelace"},
                {"@id": "#bob", "@type": "Person", "name": "Bob"},
            ]
        }

        assert _read(_page(_json_ld(graph))).author == "Ada Lovelace, Bob"

    def test_an_unparseable_block_is_skipped(self):
        html = _page(
            '<script type="application/ld+json">{oops</script>' + _json_ld(ARTICLE)
        )

        assert _read(html).date_modified == "2026-06-16T12:00:00Z"

    def test_json_ld_wins_over_meta(self):
        meta = '<meta property="article:modified_time" content="2020-01-01">'

        assert _read(_page(meta + _json_ld(ARTICLE))).date_modified == (
            "2026-06-16T12:00:00Z"
        )


class TestMeta:
    def test_meta_tags_give_every_field(self):
        head = (
            '<meta name="author" content="Ada Lovelace">'
            '<meta property="article:published_time" content="2026-08-20T18:00:00-07:00">'
            '<meta property="article:modified_time" content="2026-08-30T21:09:30-07:00">'
        )

        metadata = _read(_page(head))

        assert (metadata.author, metadata.date_published, metadata.date_modified) == (
            "Ada Lovelace",
            "2026-08-20T18:00:00-07:00",
            "2026-08-30T21:09:30-07:00",
        )

    def test_an_author_url_is_not_a_name(self):
        head = '<meta property="article:author" content="https://facebook.com/ada">'

        assert _read(_page(head)).author is None

    def test_itemprop_dates_are_read_from_datetime(self):
        body = '<time itemprop="dateModified" datetime="2026-01-02">2 Jan</time>'

        assert _read(_page(body=body)).date_modified == "2026-01-02"


class TestPage:
    def test_a_byline_link_and_time_in_the_main_content(self):
        body = (
            '<article><h1>T</h1><p><a href="/blog/author/ada">Ada Lovelace</a> | '
            '<time datetime="2023-12-18T09:00:00Z">December 18</time></p></article>'
        )

        metadata = _read(_page(body=body))

        assert (metadata.author, metadata.date_published) == (
            "Ada Lovelace",
            "2023-12-18T09:00:00Z",
        )

    def test_rel_author_is_a_byline(self):
        body = '<main><a rel="author" href="/ada">Ada Lovelace</a></main>'

        assert _read(_page(body=body)).author == "Ada Lovelace"

    def test_a_byline_outside_the_main_content_is_ignored(self):
        body = (
            '<aside><a href="/author/bob">Bob</a><time datetime="2020-01-01">x</time></aside>'
            f"<main><p>{'Post text. ' * 10}</p></main>"
        )

        assert _read(_page(body=body)) == NOTHING

    def test_the_main_content_is_the_one_given(self):
        body = (
            '<aside><a href="/author/bob">Bob</a><time datetime="2020-01-01">x</time></aside>'
            '<main><a href="/author/ada">Ada</a><time datetime="2023-12-18">y</time></main>'
        )
        asides = MainContent(selectors=("//aside",), min_text_share=0)

        metadata = read_metadata(parse(_page(body=body), URL), asides)

        assert (metadata.author, metadata.date_published) == ("Bob", "2020-01-01")

    def test_a_time_in_the_page_is_never_the_modified_date(self):
        body = '<main><time datetime="2023-12-18">December 18</time></main>'

        assert _read(_page(body=body)).date_modified is None

    @pytest.mark.parametrize("html", ["", " \n"])
    def test_an_empty_page_has_no_metadata(self, html):
        assert _read(html) == NOTHING


class TestIsoDate:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("2026-01-02", "2026-01-02"),
            ("2026-08-30T21:09:30-07:00", "2026-08-30T21:09:30-07:00"),
            ("2026-01-02T10:00+05:30", "2026-01-02T10:00:00+05:30"),
            ("2026-01-02T10:00:00+0000", "2026-01-02T10:00:00Z"),
            ("2015-08-18 11:14:21 +0000", "2015-08-18T11:14:21Z"),
        ],
    )
    def test_an_iso_date_or_date_time_with_offset_is_kept(self, text, expected):
        assert iso_date(text) == expected

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("2021-09-10T11:16:32.000Z", "2021-09-10T11:16:32Z"),
            ("2026-08-30T21:09:30.003190-07:00", "2026-08-30T21:09:30-07:00"),
        ],
    )
    def test_fractions_of_a_second_are_dropped(self, text, expected):
        assert iso_date(text) == expected

    def test_a_date_time_without_offset_gives_its_date(self):
        assert iso_date("2026-11-19T14:06:20.852311") == "2026-11-19"

    def test_surrounding_whitespace_is_ignored(self):
        assert iso_date(" 2026-01-02\n") == "2026-01-02"

    @pytest.mark.parametrize(
        "text",
        [
            "10 December 2025",
            "10 Dec 2025",
            "December 10, 2025",
            "Dec 10, 2025",
            "December 10 2025",
            "dec 10, 2025",
        ],
    )
    def test_a_date_with_the_month_as_a_word_is_read(self, text):
        assert iso_date(text) == "2025-12-10"

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "yesterday",
            "2024",
            "2026-13-01",
            "03/04/2025",
            "04.03.2025",
            "10 December 25",
            "2015-08-18 11:14:21 +0000 +0000",
        ],
    )
    def test_anything_else_is_not_a_date(self, text):
        assert iso_date(text) is None


class TestDates:
    def test_dates_are_written_in_iso_8601(self):
        article = {**ARTICLE, "datePublished": "2021-09-10T11:16:32.000Z"}
        body = '<p itemprop="dateModified" content="31 July 2026">31 July 2026</p>'

        metadata = _read(_page(_json_ld({**article, "dateModified": ""}), body))

        assert (metadata.date_published, metadata.date_modified) == (
            "2021-09-10T11:16:32Z",
            "2026-07-31",
        )

    def test_a_value_that_is_not_a_date_gives_way_to_the_next_source(self):
        head = (
            _json_ld({**ARTICLE, "datePublished": "2015-08-18 11:14:21 +0000 +0000"})
            + '<meta property="article:published_time" content="last week">'
            + '<meta itemprop="datePublished" content="2015-08-18">'
        )

        assert _read(_page(head)).date_published == "2015-08-18"

    def test_a_time_in_the_page_that_is_not_a_date_is_skipped(self):
        body = (
            '<main><time datetime="PT5M">5 min</time>'
            '<time datetime="2023-12-18T09:00:00.000Z">Dec 18</time></main>'
        )

        assert _read(_page(body=body)).date_published == "2023-12-18T09:00:00Z"

    def test_no_valid_value_leaves_the_field_out(self):
        head = '<meta property="article:modified_time" content="03/04/2025">'

        assert _read(_page(head)).date_modified is None


class TestTitle:
    def test_the_article_headline_comes_first(self):
        head = (
            '<title>Site | Post</title><meta property="og:title" content="OG Post">'
            + _json_ld({**ARTICLE, "headline": "Post"})
        )

        assert _read(_page(head)).title == "Post"

    def test_then_og_title(self):
        head = '<title>Site | Post</title><meta property="og:title" content="OG Post">'

        assert _read(_page(head)).title == "OG Post"

    def test_then_the_title_element_with_its_whitespace_collapsed(self):
        assert _read(_page("<title>\n  Site |\n Post </title>")).title == "Site | Post"

    def test_an_svg_title_is_not_the_pages(self):
        body = "<svg><title>Close icon</title></svg><p>Text</p>"

        assert _read(_page(body=body)).title is None


class TestLanguage:
    def test_is_the_html_lang_attribute(self):
        assert _read('<html lang=" en-US "><body>x</body></html>').language == "en-US"

    @pytest.mark.parametrize("html", ['<html lang=""><body>x</body></html>', _page()])
    def test_an_empty_or_missing_lang_gives_none(self, html):
        assert _read(html).language is None
