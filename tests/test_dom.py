import pytest

from webharvest.dom import (
    noscript_text,
    parse,
    parse_fragment,
    serialise,
    serialise_elements,
    visible_strings,
    visible_text,
)


pytestmark = pytest.mark.unit

URL = "https://example.com/docs/page"
WAYBACK = "https://web.archive.org/web/20220819115703id_/https://www.apexsql.com/sql-tools-diff.aspx"


class TestParse:
    def test_gives_the_document_tree(self):
        dom = parse("<html><body><p>Hello</p></body></html>", URL)

        assert dom.root.tag == "html"
        assert dom.root.findtext("body/p") == "Hello"

    @pytest.mark.parametrize("html", ["", " \n\t", "<!-- only a comment -->"])
    def test_input_without_elements_gives_an_empty_document(self, html):
        dom = parse(html, URL)

        assert dom.root.tag == "html"
        assert dom.root.find("body") is not None
        assert not dom.root.find("body").text_content()

    def test_reads_a_page_that_starts_with_an_xml_declaration(self):
        html = (
            '<?xml version="1.0" encoding="utf-8"?><html><body><p>Hi</p></body></html>'
        )

        assert parse(html, URL).root.findtext("body/p") == "Hi"

    def test_keeps_the_page_url(self):
        html = '<html><head><base href="/v2/"></head><body><p>x</p></body></html>'

        assert parse(html, URL).url == URL

    def test_the_base_url_is_the_page_url_without_a_base_element(self):
        assert parse("<p>x</p>", URL).base_url == URL

    def test_the_base_url_is_the_base_href_resolved_against_the_page_url(self):
        html = '<html><head><base href="/v2/"></head><body><p>x</p></body></html>'

        assert parse(html, URL).base_url == "https://example.com/v2/"

    def test_the_base_href_keeps_empty_path_segments(self):
        html = '<html><head><base href="docs/"></head><body><p>x</p></body></html>'

        assert parse(html, WAYBACK).base_url == (
            "https://web.archive.org/web/20220819115703id_/https://www.apexsql.com/docs/"
        )

    def test_a_base_element_without_href_is_ignored(self):
        html = '<html><head><base target="_blank"></head><body>x</body></html>'

        assert parse(html, URL).base_url == URL

    @pytest.mark.parametrize(
        "html",
        [
            "<!DOCTYPE html><html><body>x</body></html>",
            "﻿  <!doctype html><p>x</p>",
            '<?xml version="1.0"?>\n<!-- generated --><!DOCTYPE html><p>x</p>',
        ],
    )
    def test_a_source_doctype_is_recorded(self, html):
        assert parse(html, URL).had_doctype

    @pytest.mark.parametrize(
        "html", ["<html><body>x</body></html>", "<p>x</p><!DOCTYPE html>", ""]
    )
    def test_no_source_doctype_is_recorded(self, html):
        assert not parse(html, URL).had_doctype


class TestSerialise:
    def test_keeps_the_source_doctype(self):
        html = "<!DOCTYPE html><html><body><p>x</p></body></html>"

        assert serialise(parse(html, URL)) == (
            "<!DOCTYPE html>\n<html><body><p>x</p></body></html>"
        )

    @pytest.mark.parametrize(
        "html", ["<!DOCTYPE html>", "<!-- empty --><!doctype html>\n"]
    )
    def test_keeps_the_doctype_of_a_source_without_elements(self, html):
        assert (
            serialise(parse(html, URL)) == "<!DOCTYPE html>\n<html><body></body></html>"
        )

    def test_adds_no_doctype_to_a_source_without_one(self):
        html = "<html><body><p>x</p></body></html>"

        assert serialise(parse(html, URL)) == html

    def test_shows_changes_made_to_the_tree(self):
        dom = parse("<html><body><p>x</p></body></html>", URL)
        dom.root.find("body/p").text = "y"

        assert serialise(dom) == "<html><body><p>y</p></body></html>"


class TestSerialiseElements:
    def test_one_element_per_line_in_the_order_given(self):
        dom = parse("<body><article>A</article><nav>N</nav><article>B</article>", URL)

        html = serialise_elements(dom.root.findall("body/article"))

        assert html == "<article>A</article>\n<article>B</article>"

    def test_leaves_out_the_text_that_follows_an_element(self):
        dom = parse("<body><main>Post</main> Share this <footer>F</footer></body>", URL)

        assert serialise_elements([dom.root.find("body/main")]) == "<main>Post</main>"


class TestVisibleText:
    def test_whitespace_runs_count_as_one_space(self):
        dom = parse("<body><p>  Hello\n\n  <b>big</b>\tworld </p></body>", URL)

        assert visible_text(dom.root) == "Hello big world"

    def test_scripts_styles_and_noscript_are_not_visible(self):
        dom = parse(
            "<body><script>var x;</script><style>p{}</style>"
            "<noscript>Enable JS</noscript><p>Text</p></body>",
            URL,
        )

        assert visible_text(dom.root) == "Text"


class TestNoscriptText:
    def test_the_text_of_noscript_without_its_styles(self):
        dom = parse(
            "<body><p>Text</p><noscript><style>p{}</style><p>For readers\n"
            " <b>without</b> scripts</p></noscript></body>",
            URL,
        )

        assert noscript_text(dom.root) == "For readers without scripts"

    def test_an_element_inside_a_noscript(self):
        dom = parse("<body><noscript><main>Post</main></noscript></body>", URL)

        assert noscript_text(dom.root.find(".//main")) == "Post"

    def test_a_page_without_noscript_has_none(self):
        dom = parse("<body><p>Text</p></body>", URL)

        assert noscript_text(dom.root) == ""


class TestVisibleStrings:
    def test_each_text_a_reader_sees_apart_in_document_order(self):
        dom = parse("<body><td>Foo</td><td>Bar</td><p>Hello <b>big</b></p></body>", URL)

        assert visible_strings(dom.root) == ["Foo", "Bar", "Hello ", "big"]

    def test_scripts_styles_and_noscript_are_not_visible(self):
        dom = parse(
            "<body><script>var x;</script><noscript>JS</noscript><p>Text</p></body>",
            URL,
        )

        assert visible_strings(dom.root) == ["Text"]


class TestParseFragment:
    def test_the_elements_are_under_one_container(self):
        fragment = parse_fragment("<main><h1>T</h1></main>\n<article>A</article>")

        assert [child.tag for child in fragment] == ["main", "article"]

    def test_a_serialised_body_keeps_its_content(self):
        fragment = parse_fragment("<body><p>Text</p></body>")

        assert visible_text(fragment) == "Text"

    def test_an_empty_string_is_an_empty_container(self):
        assert len(parse_fragment("")) == 0
