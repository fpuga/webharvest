import pytest

from webharvest.decode import decode


pytestmark = pytest.mark.unit

CAFE = "Café"


class TestHtml:
    @pytest.mark.parametrize(
        "content_type",
        [
            "text/html; charset=ISO-8859-1",
            'text/html; charset="ISO-8859-1"',
            "text/html; charset='iso-8859-1'; boundary=x",
            "text/html;Charset=latin-1",
        ],
    )
    def test_the_header_charset_decodes_the_page(self, content_type):
        body = f"<p>{CAFE}</p>".encode("latin-1")

        assert CAFE in decode(body, content_type)

    @pytest.mark.parametrize(
        "meta",
        [
            '<meta charset="windows-1252">',
            "<meta charset=windows-1252>",
            '<meta http-equiv="Content-Type" content="text/html; charset=windows-1252">',
        ],
    )
    def test_a_meta_charset_is_the_fallback(self, meta):
        body = f"<html><head>{meta}</head><body>{CAFE}</body></html>".encode("cp1252")

        assert CAFE in decode(body, "text/html")

    def test_the_header_wins_over_the_meta(self):
        body = f'<meta charset="windows-1252"><p>{CAFE}</p>'.encode()

        assert CAFE in decode(body, "text/html; charset=utf-8")

    def test_unknown_labels_fall_back_to_utf8(self):
        body = f'<meta charset="x-unknown"><p>{CAFE}</p>'.encode()

        assert CAFE in decode(body, "text/html; charset=bogus")

    def test_a_meta_after_the_first_1024_bytes_is_ignored(self):
        body = ("<!--" + "x" * 1024 + '--><meta charset="windows-1252">').encode()
        body += CAFE.encode()

        assert CAFE in decode(body, "text/html")

    def test_without_content_type_the_page_is_decoded_as_html(self):
        body = f'<meta charset="windows-1252"><p>{CAFE}</p>'.encode("cp1252")

        assert CAFE in decode(body, "")

    def test_undecodable_bytes_are_replaced(self):
        assert "\ufffd" in decode(b"<p>\xff</p>", "text/html; charset=utf-8")
