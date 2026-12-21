import json
from dataclasses import replace
from pathlib import Path

import pytest

from bench.corpus import (
    STATIC,
    Case,
    SkippedError,
    check_replayable,
    extra_urls_sha256,
    load_page,
)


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


class TestReplayable:
    def test_a_captured_case_is_replayable(self, tmp_path):
        check_replayable(snapshot(tmp_path, b"<p>Docs</p>", "text/html"), tmp_path)

    def test_a_live_only_case_is_skipped(self, tmp_path):
        captured = snapshot(tmp_path, b"<p>Docs</p>", "text/html")

        with pytest.raises(SkippedError, match="live only"):
            check_replayable(replace(captured, live_only=True), tmp_path)

    def test_a_connect_timeout_that_did_not_recur_is_skipped(self, tmp_path):
        captured = snapshot(tmp_path, b"<p>Docs</p>", "text/html")
        conditional = replace(captured, expect={"diagnostic": "connect_timeout"})

        with pytest.raises(SkippedError, match="conditional"):
            check_replayable(conditional, tmp_path)

    def test_a_case_without_snapshot_is_skipped(self, tmp_path):
        missing = Case("missing", URL, "extraction", "reproducible", (), {})

        with pytest.raises(SkippedError, match="no snapshot"):
            check_replayable(missing, tmp_path)


def with_extra(root: Path, files: dict[str, bytes]) -> Case:
    """A captured page whose extra URLs saved ``files``, in order."""
    case = snapshot(root, b"<p>Docs</p>", "text/html")
    meta_file = root / case.id / "meta.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    meta["extra"] = [{"requested_url": f"{URL}/{name}", "file": name} for name in files]
    meta_file.write_text(json.dumps(meta), encoding="utf-8")
    for name, body in files.items():
        (root / case.id / name).write_bytes(body)
    return case


class TestExtraUrlsFingerprint:
    def test_a_case_without_extra_urls_has_none(self, tmp_path):
        assert (
            extra_urls_sha256(snapshot(tmp_path, b"<p/>", "text/html"), tmp_path)
            is None
        )

    def test_a_recaptured_extra_url_changes_it(self, tmp_path):
        case = with_extra(tmp_path / "before", {"extra-1.html": b"<urlset/>"})
        recaptured = with_extra(
            tmp_path / "after", {"extra-1.html": b"<urlset></urlset>"}
        )

        assert extra_urls_sha256(case, tmp_path / "before") != extra_urls_sha256(
            recaptured, tmp_path / "after"
        )
