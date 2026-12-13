import pytest

from bench.scope import scope


pytestmark = pytest.mark.unit


class TestScope:
    def test_main_is_the_scope(self):
        html = "<html><body><nav>Menu</nav><main><p>Text</p></main></body></html>"

        assert scope(html) == "<main><p>Text</p></main>"

    @pytest.mark.parametrize("html", ["", " \n\t"])
    def test_empty_page_has_an_empty_scope(self, html):
        assert scope(html) == ""

    def test_matches_with_little_of_the_text_give_the_body(self):
        cards = "".join(f"<article><a>Related {n}</a></article>" for n in range(3))
        html = f"<html><body><p>{'Post text. ' * 40}</p>{cards}</body></html>"

        assert scope(html).startswith("<body>")

    def test_matches_with_enough_of_the_text_are_the_scope(self):
        html = (
            "<html><body><nav>Home About Contact</nav>"
            f"<main><p>{'Post text. ' * 4}</p></main>"
            f"<footer>{'Footer. ' * 20}</footer></body></html>"
        )

        assert scope(html).startswith("<main>")

    def test_script_text_does_not_count(self):
        html = (
            f"<html><body><script>{'var x = 1; ' * 500}</script>"
            "<main><p>Short post</p></main></body></html>"
        )

        assert scope(html) == "<main><p>Short post</p></main>"
