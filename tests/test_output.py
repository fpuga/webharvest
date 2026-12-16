import dataclasses
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from webharvest.output import Frontmatter, OutputDir, OutputDirError, slug


pytestmark = pytest.mark.integration

URL = "https://example.com/post"
FRONTMATTER = Frontmatter(
    url=URL,
    final_url=URL,
    http_status=200,
    fetched_at=datetime(2026, 12, 16, 9, 30, 5, 123, tzinfo=UTC),
    title=None,
    author=None,
    date_published=None,
    date_modified=None,
    language=None,
    extractor="main(main)+markdownify 1.2.4",
    diagnostics=(),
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
        frontmatter = dataclasses.replace(
            FRONTMATTER, title="Post", diagnostics=("suspected_loss", "rendered")
        )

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
