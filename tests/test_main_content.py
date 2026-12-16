import pytest

from webharvest.dom import parse, serialise_elements
from webharvest.main_content import DEFAULT_MAIN_CONTENT, MIN_TEXT_SHARE, MainContent


pytestmark = pytest.mark.unit

URL = "https://example.com/post"


def selected_html(main_content: MainContent, html: str) -> str:
    return serialise_elements(main_content.select(parse(html, URL)).elements)


class TestSelect:
    def test_main_is_the_main_content(self):
        html = "<html><body><nav>Menu</nav><main><p>Text</p></main></body></html>"

        assert selected_html(DEFAULT_MAIN_CONTENT, html) == "<main><p>Text</p></main>"

    def test_a_match_is_the_pages_marked_region(self):
        html = "<html><body><nav>Menu</nav><main><p>Text</p></main></body></html>"

        assert DEFAULT_MAIN_CONTENT.select(parse(html, URL)).marked

    def test_only_the_outermost_matches_in_document_order(self):
        html = (
            "<body><div role='main'><article><p>One</p></article></div>"
            "<aside>Ads</aside><article><p>Two</p></article></body>"
        )

        assert selected_html(DEFAULT_MAIN_CONTENT, html) == (
            '<div role="main"><article><p>One</p></article></div>\n'
            "<article><p>Two</p></article>"
        )

    def test_no_match_gives_the_body(self):
        html = "<html><body><div><p>Text</p></div></body></html>"

        selection = DEFAULT_MAIN_CONTENT.select(parse(html, URL))

        assert serialise_elements(selection.elements) == (
            "<body><div><p>Text</p></div></body>"
        )
        assert not selection.marked

    @pytest.mark.parametrize("html", ["", " \n\t"])
    def test_an_empty_page_gives_its_empty_body(self, html):
        assert selected_html(DEFAULT_MAIN_CONTENT, html) == "<body></body>"

    def test_matches_with_little_of_the_text_give_the_body(self):
        cards = "".join(f"<article><a>Related {n}</a></article>" for n in range(3))
        html = f"<html><body><p>{'Post text. ' * 40}</p>{cards}</body></html>"

        selection = DEFAULT_MAIN_CONTENT.select(parse(html, URL))

        assert serialise_elements(selection.elements).startswith("<body>")
        assert not selection.marked

    def test_matches_with_enough_of_the_text_are_the_main_content(self):
        html = (
            "<html><body><nav>Home About Contact</nav>"
            f"<main><p>{'Post text. ' * 4}</p></main>"
            f"<footer>{'Footer. ' * 20}</footer></body></html>"
        )

        assert selected_html(DEFAULT_MAIN_CONTENT, html).startswith("<main>")

    def test_script_text_does_not_count(self):
        html = (
            f"<html><body><script>{'var x = 1; ' * 500}</script>"
            "<main><p>Short post</p></main></body></html>"
        )

        assert (
            selected_html(DEFAULT_MAIN_CONTENT, html)
            == "<main><p>Short post</p></main>"
        )

    def test_no_selectors_give_the_body(self):
        html = "<html><body><nav>Menu</nav><main><p>Text</p></main></body></html>"
        body_only = MainContent(selectors=(), min_text_share=MIN_TEXT_SHARE)

        selection = body_only.select(parse(html, URL))

        assert serialise_elements(selection.elements).startswith("<body><nav>")
        assert not selection.marked
