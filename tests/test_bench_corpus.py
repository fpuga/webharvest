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
    """The decoding rules are webharvest's (``tests/test_decode.py``)."""

    def test_the_snapshots_content_type_decodes_the_page(self, tmp_path):
        raw = f"<p>{CAFE}</p>".encode("latin-1")

        assert CAFE in html_of(tmp_path, raw, "text/html; charset=ISO-8859-1")

    def test_without_content_type_the_meta_charset_decodes_the_page(self, tmp_path):
        raw = f'<meta charset="windows-1252"><p>{CAFE}</p>'.encode("cp1252")

        assert CAFE in html_of(tmp_path, raw, None)
