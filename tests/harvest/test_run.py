from datetime import UTC, datetime

import pytest

from tests.harvest.helpers import (
    FILE,
    PAGE,
    ROBOTS,
    ROOT,
    URL,
    WEBHARVEST,
    manifest,
    markdown_files,
    pages,
    run,
)
from webharvest.diagnostics import Code
from webharvest.manifest import Outcome
from webharvest.output import OutputDirError


pytestmark = pytest.mark.integration


class TestSeveralUrls:
    def test_each_url_gets_a_record_in_the_order_requested(
        self, fake_fetcher, tmp_path
    ):
        urls = [f"https://example.com/{name}" for name in ("b", "a", "c")]
        fake_fetcher.site(ROOT, {"/b": PAGE, "/a": PAGE})
        fake_fetcher.fail(urls[2], Code.CONNECTION_ERROR)

        returned = run(fake_fetcher, tmp_path, *urls)

        assert [record["url"] for record in pages(tmp_path)] == urls
        assert [record.outcome for record in returned.records] == [
            Outcome.HARVESTED,
            Outcome.HARVESTED,
            Outcome.FAILED,
        ]

    def test_a_url_requested_twice_is_fetched_once(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        run(fake_fetcher, tmp_path, URL, URL)

        assert fake_fetcher.calls == [ROBOTS, URL]
        assert len(pages(tmp_path)) == 1

    def test_pages_with_the_same_slug_get_distinct_files(self, fake_fetcher, tmp_path):
        urls = ("https://example.com/Docs/Intro", URL)
        fake_fetcher.site(ROOT, {"/Docs/Intro": PAGE, "/docs/intro": PAGE})

        run(fake_fetcher, tmp_path, *urls)

        assert [record["file"] for record in pages(tmp_path)] == [
            FILE,
            "example.com-docs-intro-2.md",
        ]
        assert markdown_files(tmp_path) == ["example.com-docs-intro-2.md", FILE]


class TestManifest:
    def test_the_run_block_names_the_version_and_command(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})
        before = datetime.now(UTC).replace(microsecond=0)

        run(fake_fetcher, tmp_path)

        block = manifest(tmp_path)["run"]
        started_at = datetime.fromisoformat(block.pop("started_at"))
        assert before <= started_at <= datetime.now(UTC)
        assert block == {"webharvest_version": WEBHARVEST, "command": "page"}

    def test_returns_the_manifest_it_wrote(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        returned = run(fake_fetcher, tmp_path)

        [record] = returned.records
        assert (record.url, record.file, record.http_status) == (URL, FILE, 200)
        assert [page["url"] for page in pages(tmp_path)] == [URL]
        assert returned.run.command == manifest(tmp_path)["run"]["command"]

    def test_an_interrupted_run_keeps_the_pages_done(self, fake_fetcher, tmp_path):
        second = "https://example.com/second"
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})
        fake_fetcher.interrupt(second)

        with pytest.raises(KeyboardInterrupt):
            run(fake_fetcher, tmp_path, URL, second)

        assert [record["url"] for record in pages(tmp_path)] == [URL]

    def test_the_manifest_exists_before_the_first_fetch(self, fake_fetcher, tmp_path):
        fake_fetcher.interrupt(URL)

        with pytest.raises(KeyboardInterrupt):
            run(fake_fetcher, tmp_path)

        assert pages(tmp_path) == []

    def test_no_temporary_file_is_left_behind(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        run(fake_fetcher, tmp_path)

        assert sorted(path.name for path in tmp_path.iterdir()) == [
            FILE,
            "manifest.json",
        ]


class TestOutputDirectory:
    def test_an_output_directory_that_cannot_be_created_fails_before_any_fetch(
        self, fake_fetcher, tmp_path
    ):
        (tmp_path / "file").write_text("", encoding="utf-8")

        with pytest.raises(OutputDirError, match="cannot create"):
            run(fake_fetcher, tmp_path / "file" / "out")

        assert fake_fetcher.calls == []

    def test_the_output_directory_is_created_with_its_parents(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        run(fake_fetcher, tmp_path / "a" / "b")

        assert (tmp_path / "a" / "b" / FILE).is_file()

    def test_a_second_run_replaces_its_own_files_and_keeps_the_others(
        self, fake_fetcher, tmp_path
    ):
        other = "https://example.com/other"
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE, "/other": PAGE})
        run(fake_fetcher, tmp_path, URL, other)
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE.replace("Hello", "Again")})

        run(fake_fetcher, tmp_path, URL)

        assert [record["url"] for record in pages(tmp_path)] == [URL]
        assert "Again." in (tmp_path / FILE).read_text(encoding="utf-8")
        assert markdown_files(tmp_path) == [FILE, "example.com-other.md"]
