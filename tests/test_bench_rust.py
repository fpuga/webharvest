import pytest

from bench.extractors.rust import scope


pytestmark = pytest.mark.unit


class TestScope:
    def test_main_is_the_scope(self):
        html = "<html><body><nav>Menu</nav><main><p>Text</p></main></body></html>"

        assert scope(html) == "<main><p>Text</p></main>"

    @pytest.mark.parametrize("html", ["", " \n\t"])
    def test_empty_page_has_an_empty_scope(self, html):
        assert scope(html) == ""
