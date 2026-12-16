import dataclasses
import os
import stat
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from webharvest.diagnostics import Code, Diagnostic
from webharvest.manifest import Origin, Outcome, PageRecord, RunInfo
from webharvest.output import Frontmatter, OutputDir, OutputDirError, slug


pytestmark = pytest.mark.integration

URL = "https://example.com/post"
RUN = RunInfo("0.1.0", "page", datetime(2026, 12, 16, tzinfo=UTC))
PAGE = PageRecord(
    url=URL,
    final_url=URL,
    origin=Origin.REQUESTED,
    outcome=Outcome.HARVESTED,
    http_status=200,
    file=None,
    diagnostics=(),
)
FRONTMATTER = Frontmatter(
    page=PAGE,
    fetched_at=datetime(2026, 12, 16, 9, 30, 5, 123, tzinfo=UTC),
    title=None,
    author=None,
    date_published=None,
    date_modified=None,
    language=None,
    extractor="main(main)+markdownify 1.2.4",
    webharvest_version="0.1.0",
)


def written(path: Path, frontmatter: Frontmatter, markdown: str = "# Post") -> str:
    name = OutputDir(path).write_page(frontmatter, markdown)
    return (path / name).read_text(encoding="utf-8")


def fields_of(text: str) -> dict:
    _, block, _ = text.split("---\n", 2)
    return yaml.safe_load(block)


class TestWritePage:
    def test_fields_are_in_the_contracts_order_and_missing_ones_omitted(self, tmp_path):
        diagnostics = (
            Diagnostic(Code.SUSPECTED_LOSS, "a list is missing"),
            Diagnostic(Code.RENDERED, "aria-busy"),
        )
        page = dataclasses.replace(PAGE, diagnostics=diagnostics)
        frontmatter = dataclasses.replace(FRONTMATTER, page=page, title="Post")

        assert written(tmp_path, frontmatter) == (
            "---\n"
            'url: "https://example.com/post"\n'
            'final_url: "https://example.com/post"\n'
            "http_status: 200\n"
            'fetched_at: "2026-12-16T09:30:05Z"\n'
            'title: "Post"\n'
            'extractor: "main(main)+markdownify 1.2.4"\n'
            'diagnostics: ["suspected_loss", "rendered"]\n'
            'webharvest_version: "0.1.0"\n'
            "---\n"
            "\n"
            "# Post\n"
        )

    def test_every_metadata_field_found_is_written(self, tmp_path):
        metadata = {
            "title": 'Q&A: "quotes", #hash, café',
            "author": "Ada: Lovelace",
            "date_published": "2026-01-02",
            "date_modified": "2026-01-03T10:00:00+01:00",
            "language": "en",
        }

        fields = fields_of(
            written(tmp_path, dataclasses.replace(FRONTMATTER, **metadata))
        )

        assert {name: fields[name] for name in metadata} == metadata

    def test_fetched_at_is_written_in_utc(self, tmp_path):
        madrid = datetime(2026, 12, 16, 10, 30, tzinfo=timezone(timedelta(hours=1)))

        fields = fields_of(
            written(tmp_path, dataclasses.replace(FRONTMATTER, fetched_at=madrid))
        )

        assert fields["fetched_at"] == "2026-12-16T09:30:00Z"

    def test_the_markdown_ends_with_one_newline(self, tmp_path):
        assert written(tmp_path, FRONTMATTER, "\n# Post\n\n\n").endswith(
            "---\n\n# Post\n"
        )

    def test_a_directory_that_cannot_be_written_is_an_output_error(self, tmp_path):
        out = OutputDir(tmp_path / "out")
        out.path.chmod(0o500)
        try:
            with pytest.raises(OutputDirError, match="cannot write"):
                out.write_page(FRONTMATTER, "# Post")
        finally:
            out.path.chmod(0o700)


class TestFiles:
    @pytest.fixture
    def umask_022(self) -> Iterator[None]:
        previous = os.umask(0o022)
        try:
            yield
        finally:
            os.umask(previous)

    @pytest.mark.usefixtures("umask_022")
    def test_files_get_the_permissions_of_the_umask(self, tmp_path):
        out = OutputDir(tmp_path)
        name = out.write_page(FRONTMATTER, "# Post")
        out.write_manifest([], RUN)

        modes = {
            path.name: stat.S_IMODE(path.stat().st_mode) for path in tmp_path.iterdir()
        }

        assert modes == {name: 0o644, "manifest.json": 0o644}

    def test_an_interrupted_write_leaves_no_temporary_file(self, tmp_path, monkeypatch):
        out = OutputDir(tmp_path)

        def interrupted(*_args: object) -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr(Path, "replace", interrupted)
        with pytest.raises(KeyboardInterrupt):
            out.write_manifest([], RUN)

        assert list(tmp_path.iterdir()) == []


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
