import os
import stat
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.fakes import FakeFetcher
from tests.helpers import html_response, http_response
from webharvest.diagnostics import Code
from webharvest.frontmatter import Frontmatter
from webharvest.images import ImageDownloadError
from webharvest.manifest import Manifest, Origin, Outcome, PageRecord, RunInfo
from webharvest.metadata import Metadata
from webharvest.output import DirectoryImageSink, OutputDir, OutputDirError, PageFiles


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
    metadata=Metadata(),
    extractor="main(main)+markdownify 1.2.4",
    webharvest_version="0.1.0",
)


PNG = b"\x89PNG\r\n\x1a\n"
"""The signature a PNG file starts with: enough bytes to stand for an image."""
PNG_BASE64 = "iVBORw0KGgo="


NO_FETCHES = FakeFetcher()
"""The downloader of a page whose directory keeps web images as links."""


def output_dir(path: Path) -> OutputDir:
    """An ``OutputDir`` that keeps web images as links: it never fetches."""
    return OutputDir(path, download_images=False)


def page_files(out: OutputDir, url: str = URL) -> PageFiles:
    """The files of a page whose directory keeps web images as links."""
    return out.page_files(url, downloader=NO_FETCHES)


def written(path: Path, frontmatter: Frontmatter, markdown: str = "# Post") -> str:
    name = page_files(output_dir(path)).write(frontmatter, markdown)
    return (path / name).read_text(encoding="utf-8")


def image_response(url: str, body: bytes = PNG, media_type: str = "image/png"):
    return http_response(url, body, headers={"content-type": media_type})


class TestOutputDir:
    def test_an_empty_directory_is_used(self, tmp_path):
        assert output_dir(tmp_path).path == tmp_path

    @pytest.mark.parametrize(
        ("name", "create"),
        [("notes.md", Path.touch), (".hidden", Path.touch), ("folder", Path.mkdir)],
    )
    def test_a_directory_that_holds_anything_is_refused(self, tmp_path, name, create):
        create(tmp_path / name)

        with pytest.raises(OutputDirError, match=r"is not empty"):
            output_dir(tmp_path)

        assert [path.name for path in tmp_path.iterdir()] == [name]

    def test_a_file_is_not_a_directory(self, tmp_path):
        (tmp_path / "out").write_bytes(b"")

        with pytest.raises(OutputDirError, match=r"out is not a directory$"):
            output_dir(tmp_path / "out")

    def test_a_broken_symlink_is_not_a_directory(self, tmp_path):
        (tmp_path / "out").symlink_to(tmp_path / "gone")

        with pytest.raises(OutputDirError, match=r"out is not a directory$"):
            output_dir(tmp_path / "out")

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads any directory")
    def test_a_directory_that_cannot_be_read_is_an_output_error(self, tmp_path):
        tmp_path.chmod(0o300)
        try:
            with pytest.raises(OutputDirError, match="cannot read"):
                output_dir(tmp_path)
        finally:
            tmp_path.chmod(0o700)


class TestPageFiles:
    def test_the_page_is_named_by_the_slug_of_its_url(self, tmp_path):
        assert page_files(output_dir(tmp_path)).write(FRONTMATTER, "# Post") == (
            "example.com-post.md"
        )

    def test_a_slug_taken_in_the_harvest_gets_a_number(self, tmp_path):
        out = output_dir(tmp_path)
        first, second = page_files(out), page_files(out, URL.upper())

        assert (first.slug, second.slug) == ("example.com-post", "example.com-post-2")

    def test_the_images_folder_shares_the_slug(self, tmp_path):
        files = page_files(output_dir(tmp_path))

        assert files.images.localise(f"data:image/png;base64,{PNG_BASE64}", 1) == (
            "example.com-post.images/01-image.png"
        )

    def test_discarding_removes_the_saved_images_and_frees_the_slug(self, tmp_path):
        out = output_dir(tmp_path)
        files = page_files(out)
        files.images.localise(f"data:image/png;base64,{PNG_BASE64}", 1)

        files.discard()

        assert list(tmp_path.iterdir()) == []
        assert page_files(out).slug == "example.com-post"

    def test_web_images_are_downloaded_through_the_downloader(
        self, tmp_path, fake_fetcher
    ):
        fake_fetcher.respond(image_response("https://example.com/i/a.png"))
        out = OutputDir(tmp_path, download_images=True)
        files = out.page_files(URL, downloader=fake_fetcher)

        local = files.images.localise("https://example.com/i/a.png", 1)

        assert local == "example.com-post.images/01-a.png"
        assert fake_fetcher.calls == ["https://example.com/i/a.png"]

    def test_each_page_downloads_through_the_downloader_it_names(
        self, tmp_path, fake_fetcher
    ):
        other = FakeFetcher()
        fake_fetcher.respond(image_response("https://example.com/i/a.png"))
        other.respond(image_response("https://example.com/i/b.png"))
        out = OutputDir(tmp_path, download_images=True)

        first = out.page_files(URL, downloader=fake_fetcher)
        second = out.page_files(f"{URL}/2", downloader=other)
        first.images.localise("https://example.com/i/a.png", 1)
        second.images.localise("https://example.com/i/b.png", 1)

        assert fake_fetcher.calls == ["https://example.com/i/a.png"]
        assert other.calls == ["https://example.com/i/b.png"]

    def test_a_directory_that_keeps_links_downloads_nothing(
        self, tmp_path, fake_fetcher
    ):
        files = output_dir(tmp_path).page_files(URL, downloader=fake_fetcher)

        local = files.images.localise("https://example.com/i/a.png", 1)

        assert local == "https://example.com/i/a.png"
        assert fake_fetcher.calls == []


class TestWritePage:
    def test_the_markdown_is_written_as_given_after_a_blank_line(self, tmp_path):
        # A text page's first-line indentation is content.
        assert written(tmp_path, FRONTMATTER, "    indented\n").endswith(
            "---\n\n    indented\n"
        )

    def test_a_directory_that_cannot_be_written_is_an_output_error(self, tmp_path):
        out = output_dir(tmp_path / "out")
        out.path.chmod(0o500)
        try:
            with pytest.raises(OutputDirError, match="cannot write"):
                page_files(out).write(FRONTMATTER, "# Post")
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
        out = output_dir(tmp_path)
        name = page_files(out).write(FRONTMATTER, "# Post")
        out.write_manifest(Manifest((), RUN))

        modes = {
            path.name: stat.S_IMODE(path.stat().st_mode) for path in tmp_path.iterdir()
        }

        assert modes == {name: 0o644, "manifest.json": 0o644}

    def test_an_interrupted_write_leaves_no_temporary_file(self, tmp_path, monkeypatch):
        out = output_dir(tmp_path)

        def interrupted(*_args: object) -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr(Path, "replace", interrupted)
        with pytest.raises(KeyboardInterrupt):
            out.write_manifest(Manifest((), RUN))

        assert list(tmp_path.iterdir()) == []


def sink(tmp_path: Path, downloader: FakeFetcher | None) -> DirectoryImageSink:
    return DirectoryImageSink(tmp_path / "post.images", downloader=downloader)


class TestDataImages:
    def test_are_decoded_without_a_downloader(self, tmp_path):
        local = sink(tmp_path, None).localise(f"data:image/png;base64,{PNG_BASE64}", 3)

        assert local == "post.images/03-image.png"
        assert (tmp_path / "post.images" / "03-image.png").read_bytes() == PNG

    def test_are_not_fetched_with_one(self, tmp_path, fake_fetcher):
        sink(tmp_path, fake_fetcher).localise("data:image/svg+xml,%3Csvg%2F%3E", 1)

        assert (tmp_path / "post.images" / "01-image.svg").read_bytes() == b"<svg/>"
        assert fake_fetcher.calls == []

    def test_that_cannot_be_decoded_are_not_saved(self, tmp_path):
        with pytest.raises(
            ImageDownloadError, match=r"^invalid base64 in a data: URI$"
        ):
            sink(tmp_path, None).localise("data:image/png;base64,iVBOR!", 1)

        assert list(tmp_path.iterdir()) == []

    def test_removing_them_keeps_the_files_the_sink_did_not_save(self, tmp_path):
        images = sink(tmp_path, None)
        images.localise(f"data:image/png;base64,{PNG_BASE64}", 1)
        other = tmp_path / "post.images" / "07-other.png"
        other.write_bytes(PNG)

        images.remove_saved()

        assert list(other.parent.iterdir()) == [other]

    def test_a_folder_that_cannot_be_created_is_an_output_error(self, tmp_path):
        (tmp_path / "post.images").write_bytes(b"")  # a file where the folder goes

        with pytest.raises(OutputDirError, match="cannot create"):
            sink(tmp_path, None).localise(f"data:image/png;base64,{PNG_BASE64}", 1)


class TestWebImages:
    def test_are_kept_as_links_without_a_downloader(self, tmp_path):
        src = "https://example.com/i/a.png"

        assert sink(tmp_path, None).localise(src, 1) == src
        assert list(tmp_path.iterdir()) == []

    def test_are_downloaded_through_the_downloader(self, tmp_path, fake_fetcher):
        fake_fetcher.respond(image_response("https://example.com/i/a%20b?v=2", PNG, ""))

        local = sink(tmp_path, fake_fetcher).localise(
            "https://example.com/i/a%20b?v=2", 2
        )

        assert local == "post.images/02-a-b"
        assert (tmp_path / "post.images" / "02-a-b").read_bytes() == PNG
        assert fake_fetcher.calls == ["https://example.com/i/a%20b?v=2"]

    def test_are_named_with_the_extension_of_their_type(self, tmp_path, fake_fetcher):
        fake_fetcher.respond(
            image_response("https://example.com/logo", PNG, "image/svg+xml")
        )

        local = sink(tmp_path, fake_fetcher).localise("https://example.com/logo", 1)

        assert local == "post.images/01-logo.svg"

    def test_an_image_used_twice_is_downloaded_once(self, tmp_path, fake_fetcher):
        src = "https://example.com/i/tick.png"
        fake_fetcher.respond(image_response(src))
        images = sink(tmp_path, fake_fetcher)

        locals_ = [images.localise(src, 1), images.localise(src, 5)]

        assert locals_ == ["post.images/01-tick.png", "post.images/01-tick.png"]
        assert fake_fetcher.calls == [src]

    def test_a_failed_fetch_names_its_diagnostic_and_is_not_retried(
        self, tmp_path, fake_fetcher
    ):
        src = "https://gone.example/a.png"
        fake_fetcher.fail(src, Code.DNS_ERROR, "Name or service not known")
        images = sink(tmp_path, fake_fetcher)

        for index in (1, 2):
            with pytest.raises(
                ImageDownloadError, match=r"^dns_error \(Name or service not known\)$"
            ):
                images.localise(src, index)

        assert fake_fetcher.calls == [src]

    def test_a_response_that_is_not_the_image_is_not_saved(
        self, tmp_path, fake_fetcher
    ):
        src = "https://example.com/a.png"
        fake_fetcher.respond(html_response(src, status=404))

        with pytest.raises(ImageDownloadError, match=r"^HTTP 404 \(Not Found\)$"):
            sink(tmp_path, fake_fetcher).localise(src, 1)

        assert list(tmp_path.iterdir()) == []

    def test_an_unparsable_url_is_a_failure_without_a_fetch(
        self, tmp_path, fake_fetcher
    ):
        with pytest.raises(ImageDownloadError, match=r"^invalid URL \("):
            sink(tmp_path, fake_fetcher).localise("http://[::1/a.png", 1)

        assert fake_fetcher.calls == []

    @pytest.mark.parametrize(
        "src", ["", "ftp://example.com/a.png", "blob:https://example.com/1", "a.png"]
    )
    def test_other_values_are_kept_as_they_are(self, tmp_path, fake_fetcher, src):
        assert sink(tmp_path, fake_fetcher).localise(src, 1) == src
        assert fake_fetcher.calls == []
