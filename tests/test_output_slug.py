import pytest

from webharvest.output import slug


pytestmark = pytest.mark.unit


class TestSlug:
    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            ("https://example.com/", "example.com"),
            ("https://example.com", "example.com"),
            ("https://Example.com/Docs/Intro/", "example.com-docs-intro"),
            ("https://example.com/a/index.html", "example.com-a-index.html"),
            (
                "https://example.com/search?q=a+b&page=2",
                "example.com-search-q-a-b-page-2",
            ),
            ("https://example.com/page#section", "example.com-page"),
            ("http://localhost:8000/a", "localhost-a"),
            ("https://example.com/caf%C3%A9/ñ", "example.com-caf-c3-a9"),
        ],
    )
    def test_names_the_host_path_and_query(self, url, expected):
        assert slug(url) == expected

    def test_is_cut_to_100_characters_without_a_trailing_dash(self):
        url = "https://example.com/" + "word-" * 40

        name = slug(url)

        assert len(name) <= 100
        assert name.startswith("example.com-word-word")
        assert not name.endswith("-")
