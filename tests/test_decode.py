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
            "text/html;Charset=latin1",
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


class TestWhatwgLabels:
    """Labels mean what the WHATWG Encoding standard says, as in a browser."""

    @pytest.mark.parametrize("label", ["iso-8859-1", "latin1", "us-ascii"])
    def test_latin1_and_ascii_labels_decode_as_windows_1252(self, label):
        body = "<p>“quoted”</p>".encode("cp1252")

        assert "“quoted”" in decode(body, f"text/html; charset={label}")

    @pytest.mark.parametrize("label", ["base64", "rot13", "utf-7", "cp037"])
    def test_a_label_outside_the_standard_falls_back_to_utf8(self, label):
        body = f"<p>{CAFE}</p>".encode()

        assert CAFE in decode(body, f"text/html; charset={label}")

    def test_a_utf16_header_label_is_honoured(self):
        body = f"<p>{CAFE}</p>".encode("utf-16-le")

        assert CAFE in decode(body, "text/html; charset=utf-16")

    @pytest.mark.parametrize("label", ["utf-16", "utf-16le", "utf-16be"])
    def test_a_utf16_meta_means_utf8(self, label):
        body = f'<meta charset="{label}"><p>{CAFE}</p>'.encode()

        assert CAFE in decode(body, "text/html")

    def test_an_x_user_defined_meta_means_windows_1252(self):
        body = '<meta charset="x-user-defined"><p>“quoted”</p>'.encode("cp1252")

        assert "“quoted”" in decode(body, "text/html")


class TestByteOrderMark:
    def test_a_utf8_bom_wins_over_the_header_and_is_removed(self):
        body = b"\xef\xbb\xbf" + f"<p>{CAFE}</p>".encode()

        text = decode(body, "text/html; charset=windows-1252")

        assert text == f"<p>{CAFE}</p>"

    @pytest.mark.parametrize(
        ("bom", "codec"), [(b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")]
    )
    def test_a_utf16_bom_wins_over_the_meta(self, bom, codec):
        body = bom + f'<meta charset="windows-1252"><p>{CAFE}</p>'.encode(codec)

        assert CAFE in decode(body, "text/html")


class TestText:
    """Text pages: the header's charset or a byte order mark, never a ``<meta>``."""

    @pytest.mark.parametrize("media_type", ["text/plain", "text/markdown"])
    def test_a_meta_charset_in_text_is_only_text(self, media_type):
        body = f'<meta charset="windows-1252"> {CAFE}'.encode()

        assert CAFE in decode(body, media_type)

    def test_the_header_charset_decodes_the_text(self):
        body = CAFE.encode("latin-1")

        assert decode(body, "text/plain; charset=ISO-8859-1") == CAFE

    def test_without_a_charset_text_is_utf8(self):
        assert decode(CAFE.encode(), "text/markdown") == CAFE

    @pytest.mark.parametrize(
        ("bom", "codec"),
        [
            (b"\xef\xbb\xbf", "utf-8"),
            (b"\xff\xfe", "utf-16-le"),
            (b"\xfe\xff", "utf-16-be"),
        ],
    )
    def test_a_byte_order_mark_decodes_the_text_and_is_removed(self, bom, codec):
        body = bom + f"# {CAFE}\n".encode(codec)

        assert decode(body, "text/plain; charset=utf-8") == f"# {CAFE}\n"

    def test_undecodable_bytes_are_replaced(self):
        assert decode(b"a\xffb", "text/plain") == "a\ufffdb"

    @pytest.mark.parametrize(
        ("charset", "codec"), [("utf-16", "utf-16-le"), ("utf-16be", "utf-16-be")]
    )
    def test_a_declared_utf16_charset_decodes_text_without_a_byte_order_mark(
        self, charset, codec
    ):
        body = f"# {CAFE}\n".encode(codec)

        assert decode(body, f"text/plain; charset={charset}") == f"# {CAFE}\n"
