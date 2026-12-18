import pytest

from webharvest.media_type import is_text_page, parse_media_type


pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("content_type", "media_type"),
    [
        ("text/html", "text/html"),
        ("text/html; charset=utf-8", "text/html"),
        ("Text/Markdown;charset=UTF-8; variant=GFM", "text/markdown"),
        ("  application/xhtml+xml  ; q=1", "application/xhtml+xml"),
        ("", ""),
    ],
)
def test_the_media_type_is_the_content_type_without_parameters_in_lower_case(
    content_type: str, media_type: str
):
    assert parse_media_type(content_type) == media_type


@pytest.mark.parametrize(
    "media_type", ["text/plain", "text/markdown", "text/x-markdown"]
)
def test_plain_text_and_markdown_are_text_pages(media_type: str):
    assert is_text_page(media_type)


@pytest.mark.parametrize(
    "media_type", ["text/html", "application/xhtml+xml", "text/x-rst", "text/csv", ""]
)
def test_html_other_text_and_untyped_responses_are_not_text_pages(media_type: str):
    assert not is_text_page(media_type)
