import json

import pytest

from bench.metadata import read_metadata


pytestmark = pytest.mark.unit

URL = "https://example.com/post"


def _page(head: str = "", body: str = "") -> str:
    return f"<html><head>{head}</head><body>{body}</body></html>"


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
        assert read_metadata(_page(_json_ld(ARTICLE)), URL) == {
            "author": "Ada Lovelace",
            "date_published": "2021-09-10T11:16:32Z",
            "date_modified": "2026-06-16T12:00:00Z",
        }

    def test_a_non_article_node_gives_nothing(self):
        node = {**ARTICLE, "@type": "Organization"}

        assert read_metadata(_page(_json_ld(node)), URL)["author"] == ""

    def test_graph_members_and_id_references_are_resolved(self):
        graph = {
            "@graph": [
                {**ARTICLE, "author": [{"@id": "#ada"}, {"@id": "#bob"}]},
                {"@id": "#ada", "@type": "Person", "name": "Ada Lovelace"},
                {"@id": "#bob", "@type": "Person", "name": "Bob"},
            ]
        }

        assert (
            read_metadata(_page(_json_ld(graph)), URL)["author"] == "Ada Lovelace, Bob"
        )

    def test_an_unparseable_block_is_skipped(self):
        html = _page(
            '<script type="application/ld+json">{oops</script>' + _json_ld(ARTICLE)
        )

        assert read_metadata(html, URL)["date_modified"] == "2026-06-16T12:00:00Z"

    def test_json_ld_wins_over_meta(self):
        meta = '<meta property="article:modified_time" content="2020-01-01">'

        assert read_metadata(_page(meta + _json_ld(ARTICLE)), URL)["date_modified"] == (
            "2026-06-16T12:00:00Z"
        )


class TestMeta:
    def test_meta_tags_give_every_field(self):
        head = (
            '<meta name="author" content="Ada Lovelace">'
            '<meta property="article:published_time" content="2026-08-20T18:00:00-07:00">'
            '<meta property="article:modified_time" content="2026-08-30T21:09:30-07:00">'
        )

        assert read_metadata(_page(head), URL) == {
            "author": "Ada Lovelace",
            "date_published": "2026-08-20T18:00:00-07:00",
            "date_modified": "2026-08-30T21:09:30-07:00",
        }

    def test_an_author_url_is_not_a_name(self):
        head = '<meta property="article:author" content="https://facebook.com/ada">'

        assert read_metadata(_page(head), URL)["author"] == ""

    def test_itemprop_dates_are_read_from_datetime(self):
        body = '<time itemprop="dateModified" datetime="2026-01-02">2 Jan</time>'

        assert read_metadata(_page(body=body), URL)["date_modified"] == "2026-01-02"


class TestPage:
    def test_a_byline_link_and_time_in_the_main_content(self):
        body = (
            '<article><h1>T</h1><p><a href="/blog/author/ada">Ada Lovelace</a> | '
            '<time datetime="2023-12-18T09:00:00Z">December 18</time></p></article>'
        )

        metadata = read_metadata(_page(body=body), URL)

        assert (metadata["author"], metadata["date_published"]) == (
            "Ada Lovelace",
            "2023-12-18T09:00:00Z",
        )

    def test_rel_author_is_a_byline(self):
        body = '<main><a rel="author" href="/ada">Ada Lovelace</a></main>'

        assert read_metadata(_page(body=body), URL)["author"] == "Ada Lovelace"

    def test_a_byline_outside_the_main_content_is_ignored(self):
        body = (
            '<aside><a href="/author/bob">Bob</a><time datetime="2020-01-01">x</time></aside>'
            f"<main><p>{'Post text. ' * 10}</p></main>"
        )

        assert read_metadata(_page(body=body), URL) == {
            "author": "",
            "date_published": "",
            "date_modified": "",
        }

    def test_a_time_in_the_page_is_never_the_modified_date(self):
        body = '<main><time datetime="2023-12-18">December 18</time></main>'

        assert read_metadata(_page(body=body), URL)["date_modified"] == ""

    @pytest.mark.parametrize("html", ["", " \n"])
    def test_an_empty_page_has_no_metadata(self, html):
        assert read_metadata(html, URL) == {
            "author": "",
            "date_published": "",
            "date_modified": "",
        }
