import os
import stat
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.fakes import FakeFetcher
from tests.helpers import challenge_response, html_response, http_response
from webharvest.diagnostics import Code
from webharvest.frontmatter import Frontmatter
from webharvest.images import ImageDownloadError
from webharvest.manifest import Manifest, Origin, Outcome, PageRecord, RunInfo
from webharvest.metadata import Metadata
from webharvest.output import DirectoryImageSink, OutputDir, OutputDirError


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


def page_files(out: OutputDir, url: str = URL, *, download: bool = False):
    return out.page_files(url, fetcher=FakeFetcher(), download_images=download)


def written(path: Path, frontmatter: Frontmatter, markdown: str = "# Post") -> str:
    name = page_files(OutputDir(path)).write(frontmatter, markdown)
    return (path / name).read_text(encoding="utf-8")


def image_response(url: str, body: bytes = PNG, media_type: str = "image/png"):
    return http_response(url, body, headers={"content-type": media_type})


class TestPageFiles:
    def test_the_page_is_named_by_the_slug_of_its_url(self, tmp_path):
        assert page_files(OutputDir(tmp_path)).write(FRONTMATTER, "# Post") == (
            "example.com-post.md"
        )

    def test_a_slug_taken_in_the_harvest_gets_a_number(self, tmp_path):
        out = OutputDir(tmp_path)
        first, second = page_files(out), page_files(out, URL.upper())

        assert (first.slug, second.slug) == ("example.com-post", "example.com-post-2")

    def test_the_images_folder_shares_the_slug(self, tmp_path):
        files = page_files(OutputDir(tmp_path))

        assert files.images.localise(f"data:image/png;base64,{PNG_BASE64}", 1) == (
            "example.com-post.images/01-image.png"
        )

    def test_discarding_removes_the_saved_images_and_frees_the_slug(self, tmp_path):
        out = OutputDir(tmp_path)
        files = page_files(out)
        files.images.localise(f"data:image/png;base64,{PNG_BASE64}", 1)

        files.discard()

        assert list(tmp_path.iterdir()) == []
        assert page_files(out).slug == "example.com-post"

    def test_discarding_keeps_the_files_this_harvest_did_not_write(self, tmp_path):
        earlier = tmp_path / "example.com-post.images" / "07-earlier.png"
        earlier.parent.mkdir()
        earlier.write_bytes(PNG)
        files = page_files(OutputDir(tmp_path))
        files.images.localise(f"data:image/png;base64,{PNG_BASE64}", 1)

        files.discard()

        assert list(earlier.parent.iterdir()) == [earlier]


class TestWritePage:
    def test_the_markdown_ends_with_one_newline(self, tmp_path):
        assert written(tmp_path, FRONTMATTER, "\n# Post\n\n\n").endswith(
            "---\n\n# Post\n"
        )

    def test_a_directory_that_cannot_be_written_is_an_output_error(self, tmp_path):
        out = OutputDir(tmp_path / "out")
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
        out = OutputDir(tmp_path)
        name = page_files(out).write(FRONTMATTER, "# Post")
        out.write_manifest(Manifest((), RUN))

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
            out.write_manifest(Manifest((), RUN))

        assert list(tmp_path.iterdir()) == []


def sink(tmp_path: Path, fetcher: FakeFetcher, *, download: bool = True):
    return DirectoryImageSink(
        tmp_path / "post.images", fetcher=fetcher, download=download
    )


class TestDataImages:
    def test_are_decoded_whatever_the_download_option(self, tmp_path, fake_fetcher):
        images = sink(tmp_path, fake_fetcher, download=False)

        local = images.localise(f"data:image/png;base64,{PNG_BASE64}", 3)

        assert local == "post.images/03-image.png"
        assert (tmp_path / "post.images" / "03-image.png").read_bytes() == PNG
        assert fake_fetcher.calls == []

    @pytest.mark.parametrize(
        ("src", "saved"),
        [
            ("data:image/svg+xml,%3Csvg%2F%3E", ("01-image.svg", b"<svg/>")),
            ("data:image/jpeg;base64,/9j/", ("01-image.jpg", b"\xff\xd8\xff")),
            ("data:image/png;base64,iVBO Rw0K\nGgo", ("01-image.png", PNG)),
            ("DATA:Image/GIF;BASE64,R0lG", ("01-image.gif", b"GIF")),
            ("data:image/x-unknown;base64,AAEC", ("01-image", b"\x00\x01\x02")),
            ("data:,hello", ("01-image.txt", b"hello")),
        ],
    )
    def test_get_the_extension_of_their_type(self, tmp_path, fake_fetcher, src, saved):
        name, content = saved

        local = sink(tmp_path, fake_fetcher).localise(src, 1)

        assert local == f"post.images/{name}"
        assert (tmp_path / "post.images" / name).read_bytes() == content

    @pytest.mark.parametrize(
        ("src", "reason"),
        [
            ("data:image/png;base64", "a data: URI without a comma"),
            ("data:image/png;base64,iVBOR!", "invalid base64 in a data: URI"),
            ("data:image/png;base64,iVBORw0KG", "invalid base64 in a data: URI"),
        ],
    )
    def test_that_cannot_be_decoded_are_not_saved(
        self, tmp_path, fake_fetcher, src, reason
    ):
        with pytest.raises(ImageDownloadError, match=f"^{reason}$"):
            sink(tmp_path, fake_fetcher).localise(src, 1)

        assert list(tmp_path.iterdir()) == []

    def test_a_folder_that_cannot_be_created_is_an_output_error(
        self, tmp_path, fake_fetcher
    ):
        (tmp_path / "post.images").write_bytes(b"")  # a file where the folder goes

        with pytest.raises(OutputDirError, match="cannot create"):
            sink(tmp_path, fake_fetcher).localise(
                f"data:image/png;base64,{PNG_BASE64}", 1
            )


class TestWebImages:
    def test_are_kept_as_links_without_the_download_option(
        self, tmp_path, fake_fetcher
    ):
        src = "https://example.com/i/a.png"

        assert sink(tmp_path, fake_fetcher, download=False).localise(src, 1) == src
        assert fake_fetcher.calls == []
        assert list(tmp_path.iterdir()) == []

    def test_are_downloaded_through_the_fetcher_with_it(self, tmp_path, fake_fetcher):
        fake_fetcher.respond(image_response("https://example.com/i/a.png"))

        local = sink(tmp_path, fake_fetcher).localise("https://example.com/i/a.png", 2)

        assert local == "post.images/02-a.png"
        assert (tmp_path / "post.images" / "02-a.png").read_bytes() == PNG
        assert fake_fetcher.calls == ["https://example.com/i/a.png"]

    @pytest.mark.parametrize(
        ("served", "name"),
        [
            (
                ("https://example.com/i/Data%20Types.PNG?v=2", "image/png"),
                "01-Data-Types.PNG",
            ),
            (("https://example.com/logo?version=1", "image/svg+xml"), "01-logo.svg"),
            (("https://example.com/logo", ""), "01-logo"),
            (("https://example.com/", "image/gif"), "01-image.gif"),
            (("https://example.com/i/caf%C3%A9.jpg", "image/jpeg"), "01-caf.jpg"),
            (
                ("https://example.com/i/x." + "b" * 90, "image/png"),
                "01-x." + "b" * 74 + ".png",
            ),
            (
                ("https://example.com/i/" + "a" * 120 + ".png", "image/png"),
                "01-" + "a" * 76 + ".png",
            ),
        ],
    )
    def test_are_named_by_their_position_and_basename(
        self, tmp_path, fake_fetcher, served, name
    ):
        src, media_type = served
        fake_fetcher.respond(image_response(src, media_type=media_type))

        assert sink(tmp_path, fake_fetcher).localise(src, 1) == f"post.images/{name}"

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

    @pytest.mark.parametrize(
        ("answer", "reason"),
        [
            (lambda url: html_response(url, status=404), "HTTP 404 (Not Found)"),
            (
                lambda url: challenge_response(url, "cloudflare"),
                "challenge (Cloudflare (cf-mitigated: challenge))",
            ),
            (html_response, "text/html, not an image"),
        ],
    )
    def test_a_response_that_is_not_the_image_is_a_failure(
        self, tmp_path, fake_fetcher, answer, reason
    ):
        src = "https://example.com/a.png"
        fake_fetcher.respond(answer(src))

        with pytest.raises(ImageDownloadError) as raised:
            sink(tmp_path, fake_fetcher).localise(src, 1)

        assert str(raised.value) == reason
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
