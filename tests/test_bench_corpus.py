import json
from pathlib import Path

import pytest

from bench.corpus import STATIC, Case, load_page


pytestmark = pytest.mark.integration

URL = "https://example.com/page"
CAFE = "Café"


def snapshot(root: Path, raw: bytes, content_type: str | None) -> Case:
    directory = root / "case"
    directory.mkdir(parents=True)
    headers = {"content-type": content_type} if content_type is not None else {}
    meta = {"page": {"final_url": URL, "status": 200, "headers": headers}}
    (directory / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (directory / "page.html").write_bytes(raw)
    return Case("case", URL, "extraction", "reproducible", (), {})


def html_of(root: Path, raw: bytes, content_type: str | None) -> str:
    page, _ = load_page(snapshot(root, raw, content_type), STATIC, root)
    return page.html


class TestCharset:
    @pytest.mark.parametrize(
        "content_type",
        [
            "text/html; charset=ISO-8859-1",
            'text/html; charset="ISO-8859-1"',
            "text/html; charset='iso-8859-1'; boundary=x",
            "text/html;Charset=latin-1",
        ],
    )
    def test_header_charset_decodes_the_page(self, tmp_path, content_type):
        raw = f"<p>{CAFE}</p>".encode("latin-1")

        assert CAFE in html_of(tmp_path, raw, content_type)

    @pytest.mark.parametrize(
        "meta",
        [
            '<meta charset="windows-1252">',
            "<meta charset=windows-1252>",
            '<meta http-equiv="Content-Type" content="text/html; charset=windows-1252">',
        ],
    )
    def test_meta_charset_is_the_fallback(self, tmp_path, meta):
        raw = f"<html><head>{meta}</head><body>{CAFE}</body></html>".encode("cp1252")

        assert CAFE in html_of(tmp_path, raw, "text/html")

    def test_header_wins_over_meta(self, tmp_path):
        raw = f'<meta charset="windows-1252"><p>{CAFE}</p>'.encode()

        assert CAFE in html_of(tmp_path, raw, "text/html; charset=utf-8")

    def test_unknown_labels_fall_back_to_utf8(self, tmp_path):
        raw = f'<meta charset="x-unknown"><p>{CAFE}</p>'.encode()

        assert CAFE in html_of(tmp_path, raw, "text/html; charset=bogus")

    def test_meta_after_the_first_1024_bytes_is_ignored(self, tmp_path):
        raw = ("<!--" + "x" * 1024 + '--><meta charset="windows-1252">').encode()
        raw += CAFE.encode()

        assert CAFE in html_of(tmp_path, raw, None)

    def test_undecodable_bytes_are_replaced(self, tmp_path):
        assert "�" in html_of(tmp_path, b"<p>\xff</p>", "text/html; charset=utf-8")
