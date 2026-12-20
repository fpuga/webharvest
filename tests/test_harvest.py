import dataclasses
import json
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urljoin

import pytest
import yaml

from tests.fakes import NOT_FOUND, FakeClock, FakeFetcher, FakeRenderer
from tests.helpers import (
    challenge_response,
    html_response,
    http_response,
    text_response,
)
from webharvest import harvest as harvest_module
from webharvest.diagnostics import Code
from webharvest.extract import DEFAULT_EXTRACTOR
from webharvest.fetch import Response
from webharvest.harvest import HarvestRequest, harvest
from webharvest.manifest import Manifest, Outcome
from webharvest.output import OutputDirError
from webharvest.render import RenderMode


pytestmark = pytest.mark.integration

ROOT = "https://example.com/"
URL = "https://example.com/docs/intro"
ROBOTS = "https://example.com/robots.txt"
FILE = "example.com-docs-intro.md"
PAGE = (
    "<html><body><nav>Menu</nav><main><h1>Intro</h1><p>Hello.</p></main></body></html>"
)
WEBHARVEST = version("webharvest")


def run(  # noqa: PLR0913 - a keyword per option of the request, plus the adapters
    fetcher: FakeFetcher,
    out_dir: Path,
    *urls: str,
    download_images: bool = False,
    clock: FakeClock | None = None,
    renderer: FakeRenderer | None = None,
    render: RenderMode = RenderMode.NEVER,
    wayback: bool = False,
) -> Manifest:
    """Harvest ``urls`` (``URL`` by default) on sites without ``robots.txt``.

    Unless the test programmed one, each site's ``robots.txt`` answers 404.
    No page is rendered unless ``render`` says: the short pages of these tests
    would fire an escalation signal. Without ``renderer``, there is no Chrome.
    """
    urls = urls or (URL,)
    for url in urls:
        robots = urljoin(url, "/robots.txt")
        if robots not in fetcher.answers and robots not in fetcher.in_turn:
            fetcher.respond(html_response(robots, NOT_FOUND, status=404))
    clock = clock or FakeClock()
    return harvest(
        HarvestRequest(
            urls=urls,
            out_dir=out_dir,
            download_images=download_images,
            render=render,
            wayback=wayback,
        ),
        fetcher=fetcher,
        renderer=renderer,
        clock=clock.clock,
    )


def manifest(out_dir: Path) -> dict:
    return json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))


def pages(out_dir: Path) -> list[dict]:
    return manifest(out_dir)["pages"]


def frontmatter(path: Path) -> dict:
    _, block, _ = path.read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(block)


def markdown_files(out_dir: Path) -> list[str]:
    return sorted(path.name for path in out_dir.glob("*.md"))


class TestHarvestedPage:
    def test_the_manifest_records_the_page_as_harvested(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        run(fake_fetcher, tmp_path)

        assert pages(tmp_path) == [
            {
                "url": URL,
                "final_url": URL,
                "origin": "requested",
                "outcome": "harvested",
                "http_status": 200,
                "file": FILE,
                "diagnostics": [],
            }
        ]

    def test_the_markdown_file_holds_the_main_content(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        run(fake_fetcher, tmp_path)

        text = (tmp_path / FILE).read_text(encoding="utf-8")
        assert text.endswith("---\n\n# Intro\n\nHello.\n")
        assert "Menu" not in text

    def test_the_frontmatter_has_the_fields_found_and_omits_the_others(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})
        before = datetime.now(UTC).replace(microsecond=0)

        run(fake_fetcher, tmp_path)

        fields = frontmatter(tmp_path / FILE)
        fetched_at = datetime.fromisoformat(fields.pop("fetched_at"))
        assert before <= fetched_at <= datetime.now(UTC)
        assert fields == {
            "url": URL,
            "final_url": URL,
            "http_status": 200,
            "extractor": f"main(main)+markdownify {version('markdownify')}",
            "diagnostics": [],
            "webharvest_version": WEBHARVEST,
        }

    def test_the_frontmatter_has_the_metadata_the_page_declares(
        self, fake_fetcher, tmp_path
    ):
        head = (
            "<title>Intro | Docs</title>"
            '<meta name="author" content="Ada Lovelace">'
            '<meta property="article:published_time" content="2026-08-20T18:00:00.000Z">'
            '<meta property="article:modified_time" content="31 August 2026">'
        )
        page = f'<html lang="en"><head>{head}</head><body><main>Hi</main></body></html>'
        fake_fetcher.site(ROOT, {"/docs/intro": page})

        run(fake_fetcher, tmp_path)

        fields = frontmatter(tmp_path / FILE)
        assert list(fields)[4:9] == [
            "title",
            "author",
            "date_published",
            "date_modified",
            "language",
        ]
        assert [fields[name] for name in list(fields)[4:9]] == [
            "Intro | Docs",
            "Ada Lovelace",
            "2026-08-20T18:00:00Z",
            "2026-08-31",
            "en",
        ]

    def test_a_redirected_page_records_both_urls(self, fake_fetcher, tmp_path):
        final = "https://example.com/en/latest/intro"
        fake_fetcher.respond(
            dataclasses.replace(html_response(URL, PAGE), final_url=final)
        )

        run(fake_fetcher, tmp_path)

        [record] = pages(tmp_path)
        assert (record["url"], record["final_url"]) == (URL, final)
        assert record["file"] == "example.com-en-latest-intro.md"
        fields = frontmatter(tmp_path / record["file"])
        assert (fields["url"], fields["final_url"]) == (URL, final)

    def test_links_resolve_against_the_final_url(self, fake_fetcher, tmp_path):
        final = "https://example.com/en/latest/intro"
        page = '<main><p><a href="setup">Setup</a></p></main>'
        fake_fetcher.respond(
            dataclasses.replace(html_response(URL, page), final_url=final)
        )

        run(fake_fetcher, tmp_path)

        text = (tmp_path / "example.com-en-latest-intro.md").read_text(encoding="utf-8")
        assert text.endswith("\n[Setup](https://example.com/en/latest/setup)\n")

    def test_the_body_is_decoded_with_the_declared_charset(
        self, fake_fetcher, tmp_path
    ):
        body = "<main><p>Café</p></main>".encode("latin-1")
        headers = {"content-type": "text/html; charset=ISO-8859-1"}
        fake_fetcher.respond(http_response(URL, body, headers=headers))

        run(fake_fetcher, tmp_path)

        assert (tmp_path / FILE).read_text(encoding="utf-8").endswith("\nCafé\n")


class TestFailedAndSkippedPages:
    def test_a_fetch_without_response_fails_with_its_diagnostic(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.fail(URL, Code.DNS_ERROR, "Name or service not known")

        run(fake_fetcher, tmp_path)

        assert pages(tmp_path) == [
            {
                "url": URL,
                "final_url": None,
                "origin": "requested",
                "outcome": "failed",
                "http_status": None,
                "file": None,
                "diagnostics": [
                    {"code": "dns_error", "detail": "Name or service not known"}
                ],
            }
        ]

    def test_a_challenge_fails_and_keeps_the_status_and_final_url(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.respond(challenge_response(URL, "aws-waf"))

        run(fake_fetcher, tmp_path)

        [record] = pages(tmp_path)
        assert record["outcome"] == "failed"
        assert (record["http_status"], record["final_url"]) == (202, URL)
        assert [d["code"] for d in record["diagnostics"]] == ["challenge"]

    def test_the_body_of_an_error_status_is_not_saved(self, fake_fetcher, tmp_path):
        fake_fetcher.respond(html_response(URL, PAGE, status=404))

        run(fake_fetcher, tmp_path)

        [record] = pages(tmp_path)
        assert (record["outcome"], record["http_status"], record["file"]) == (
            "failed",
            404,
            None,
        )
        assert record["diagnostics"] == [{"code": "http_error", "detail": "Not Found"}]
        assert markdown_files(tmp_path) == []

    def test_an_unsupported_content_type_is_skipped(self, fake_fetcher, tmp_path):
        pdf = "https://example.com/manual.pdf"
        fake_fetcher.respond(
            http_response(pdf, b"%PDF-1.7", headers={"content-type": "application/pdf"})
        )

        run(fake_fetcher, tmp_path, pdf)

        [record] = pages(tmp_path)
        assert (record["outcome"], record["http_status"]) == ("skipped", 200)
        assert record["diagnostics"] == [
            {"code": "unsupported_content_type", "detail": "PDF, not processed"}
        ]

    def test_a_page_without_text_fails_with_no_content(self, fake_fetcher, tmp_path):
        fake_fetcher.respond(html_response(URL, "<html><body></body></html>"))

        run(fake_fetcher, tmp_path)

        [record] = pages(tmp_path)
        assert (record["outcome"], record["file"]) == ("failed", None)
        assert [d["code"] for d in record["diagnostics"]] == ["no_content"]
        assert markdown_files(tmp_path) == []

    def test_a_page_the_converter_cannot_convert_fails_with_no_content(
        self, fake_fetcher, fake_converter, tmp_path, monkeypatch
    ):
        # harvest has no extractor parameter (ticket 06, §10): swap the default one.
        fake_converter.fail("markdownify: too deep")
        extractor = dataclasses.replace(DEFAULT_EXTRACTOR, converter=fake_converter)
        monkeypatch.setattr(harvest_module, "DEFAULT_EXTRACTOR", extractor)
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        run(fake_fetcher, tmp_path)

        [record] = pages(tmp_path)
        assert record["outcome"] == "failed"
        assert record["diagnostics"] == [
            {"code": "no_content", "detail": "markdownify: too deep"}
        ]

    def test_a_page_with_suspected_loss_is_harvested_with_it(
        self, fake_fetcher, fake_converter, tmp_path, monkeypatch
    ):
        fake_converter.markdown = "Alpha\nBravo\nCharlie"
        extractor = dataclasses.replace(DEFAULT_EXTRACTOR, converter=fake_converter)
        monkeypatch.setattr(harvest_module, "DEFAULT_EXTRACTOR", extractor)
        fake_fetcher.respond(
            html_response(
                URL,
                "<main><ul><li>Alpha</li><li>Bravo</li><li>Charlie</li></ul></main>",
            )
        )

        run(fake_fetcher, tmp_path)

        [record] = pages(tmp_path)
        assert (record["outcome"], record["file"]) == ("harvested", FILE)
        assert record["diagnostics"] == [{"code": "suspected_loss", "detail": "li 3→0"}]
        assert frontmatter(tmp_path / FILE)["diagnostics"] == ["suspected_loss"]


IMAGES = "example.com-docs-intro.images"
PNG = b"\x89PNG\r\n\x1a\n"
DATA_PNG = "data:image/png;base64,iVBORw0KGgo="
DIAGRAM = "https://example.com/i/diagram.png"


def body_of(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("---\n", 2)[2]


def page_with_images(*images: str) -> str:
    return f"<html><body><main><p>Text.</p>{''.join(images)}</main></body></html>"


class TestImages:
    def test_a_data_image_is_saved_without_the_download_option(
        self, fake_fetcher, tmp_path
    ):
        page = page_with_images(f'<p><img src="{DATA_PNG}" alt="Chart"></p>')
        fake_fetcher.site(ROOT, {"/docs/intro": page})

        run(fake_fetcher, tmp_path)

        assert body_of(tmp_path / FILE) == (
            f"\nText.\n\n![Chart]({IMAGES}/01-image.png)\n"
        )
        assert (tmp_path / IMAGES / "01-image.png").read_bytes() == PNG

    def test_a_data_image_that_cannot_be_decoded_leaves_no_blob_in_the_markdown(
        self, fake_fetcher, tmp_path
    ):
        page = page_with_images(
            '<p><img src="data:image/png;base64,iVBOR!" alt="Chart"></p>'
        )
        fake_fetcher.site(ROOT, {"/docs/intro": page})

        (record,) = run(fake_fetcher, tmp_path).records

        assert body_of(tmp_path / FILE).endswith("![Chart](data:image/png;base64,)\n")
        assert record.diagnostics[-1].code is Code.IMAGE_DOWNLOAD_FAILED

    def test_a_web_image_stays_a_link_without_the_download_option(
        self, fake_fetcher, tmp_path
    ):
        page = page_with_images('<p><img src="/i/diagram.png" alt="Diagram"></p>')
        fake_fetcher.site(ROOT, {"/docs/intro": page})

        run(fake_fetcher, tmp_path)

        assert body_of(tmp_path / FILE).endswith(f"![Diagram]({DIAGRAM})\n")
        assert DIAGRAM not in fake_fetcher.calls
        assert not (tmp_path / IMAGES).exists()

    def test_a_web_image_is_downloaded_with_the_download_option(
        self, fake_fetcher, tmp_path
    ):
        page = page_with_images(
            f'<p><img src="{DATA_PNG}"></p><p><img src="/i/diagram.png" alt="Diagram"></p>'
        )
        fake_fetcher.site(
            ROOT,
            {
                "/docs/intro": page,
                "/i/diagram.png": http_response(
                    DIAGRAM, PNG, headers={"content-type": "image/png"}
                ),
            },
        )

        run(fake_fetcher, tmp_path, download_images=True)

        assert body_of(tmp_path / FILE).endswith(
            f'![Diagram]({IMAGES}/02-diagram.png "{DIAGRAM}")\n'
        )
        assert sorted(path.name for path in (tmp_path / IMAGES).iterdir()) == [
            "01-image.png",
            "02-diagram.png",
        ]

    def test_a_failed_download_keeps_the_link_and_the_page_harvested(
        self, fake_fetcher, tmp_path
    ):
        page = page_with_images('<p><img src="/i/diagram.png" alt="Diagram"></p>')
        fake_fetcher.site(ROOT, {"/docs/intro": page})
        fake_fetcher.respond(html_response(DIAGRAM, status=404))

        run(fake_fetcher, tmp_path, download_images=True)

        [record] = pages(tmp_path)
        assert (record["outcome"], record["file"]) == ("harvested", FILE)
        assert record["diagnostics"] == [
            {
                "code": "image_download_failed",
                "detail": "1 image not saved: HTTP 404 (Not Found)",
            }
        ]
        assert frontmatter(tmp_path / FILE)["diagnostics"] == ["image_download_failed"]
        assert body_of(tmp_path / FILE).endswith(f"![Diagram]({DIAGRAM})\n")

    def test_a_page_that_fails_after_its_images_were_saved_leaves_none(
        self, fake_fetcher, fake_converter, tmp_path, monkeypatch
    ):
        fake_converter.fail("markdownify: too deep")
        extractor = dataclasses.replace(DEFAULT_EXTRACTOR, converter=fake_converter)
        monkeypatch.setattr(harvest_module, "DEFAULT_EXTRACTOR", extractor)
        fake_fetcher.site(
            ROOT, {"/docs/intro": page_with_images(f'<img src="{DATA_PNG}">')}
        )

        run(fake_fetcher, tmp_path)

        assert pages(tmp_path)[0]["outcome"] == "failed"
        assert sorted(path.name for path in tmp_path.iterdir()) == ["manifest.json"]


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


TEXT_URL = "https://example.com/llms.txt"
TEXT_FILE = "example.com-llms.txt.md"


class TestTextPages:
    def test_a_requested_text_page_is_harvested_as_served(self, fake_fetcher, tmp_path):
        body = b"# Docs\r\n\n- [Setup](./setup.md): install it\r\n<raw> *as is*\r\n"
        fake_fetcher.respond(text_response(TEXT_URL, body))

        run(fake_fetcher, tmp_path, TEXT_URL)

        [record] = pages(tmp_path)
        assert (record["outcome"], record["file"], record["diagnostics"]) == (
            "harvested",
            TEXT_FILE,
            [],
        )
        assert body_of(tmp_path / TEXT_FILE) == (
            "\n# Docs\n\n- [Setup](./setup.md): install it\n<raw> *as is*\n"
        )

    def test_the_frontmatter_has_the_title_and_the_passthrough_extractor(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.respond(
            text_response(TEXT_URL, b"# Docs\n", content_type="text/markdown")
        )

        run(fake_fetcher, tmp_path, TEXT_URL)

        fields = frontmatter(tmp_path / TEXT_FILE)
        fields.pop("fetched_at")
        assert fields == {
            "url": TEXT_URL,
            "final_url": TEXT_URL,
            "http_status": 200,
            "title": "Docs",
            "extractor": "passthrough(text/markdown)",
            "diagnostics": [],
            "webharvest_version": WEBHARVEST,
        }

    def test_the_document_frontmatter_is_kept_fenced_under_ours(
        self, fake_fetcher, tmp_path
    ):
        body = b"---\ntitle: Home\n---\n\n<HomePage />\n"
        fake_fetcher.respond(
            text_response(TEXT_URL, body, content_type="text/markdown")
        )

        run(fake_fetcher, tmp_path, TEXT_URL)

        assert frontmatter(tmp_path / TEXT_FILE)["title"] == "Home"
        assert body_of(tmp_path / TEXT_FILE) == (
            "\n```yaml\n---\ntitle: Home\n---\n```\n\n<HomePage />\n"
        )

    def test_a_utf16_text_page_is_decoded_by_its_byte_order_mark(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.respond(
            text_response(TEXT_URL, b"\xff\xfe" + "Café\n".encode("utf-16-le"))
        )

        run(fake_fetcher, tmp_path, TEXT_URL)

        assert body_of(tmp_path / TEXT_FILE) == "\nCafé\n"

    def test_images_of_a_text_page_are_never_downloaded(self, fake_fetcher, tmp_path):
        # FakeFetcher fails the test if the image URL is fetched.
        body = f"![Diagram]({DIAGRAM})\n![Dot]({DATA_PNG})\n".encode()
        fake_fetcher.respond(
            text_response(TEXT_URL, body, content_type="text/markdown")
        )

        run(fake_fetcher, tmp_path, TEXT_URL, download_images=True)

        assert fake_fetcher.calls == [ROBOTS, TEXT_URL]
        assert body_of(tmp_path / TEXT_FILE) == "\n" + body.decode()
        assert not (tmp_path / "example.com-llms.txt.images").exists()

    def test_an_empty_text_page_fails_with_no_content(self, fake_fetcher, tmp_path):
        fake_fetcher.respond(text_response(TEXT_URL, b" \r\n\n"))

        run(fake_fetcher, tmp_path, TEXT_URL)

        [record] = pages(tmp_path)
        assert (record["outcome"], record["file"]) == ("failed", None)
        assert record["diagnostics"] == [
            {"code": "no_content", "detail": "the text is empty"}
        ]
        assert markdown_files(tmp_path) == []

    def test_a_binary_body_typed_as_text_is_skipped(self, fake_fetcher, tmp_path):
        fake_fetcher.respond(text_response(TEXT_URL, b"\x00\x01\x02"))

        run(fake_fetcher, tmp_path, TEXT_URL)

        [record] = pages(tmp_path)
        assert record["outcome"] == "skipped"
        assert record["diagnostics"] == [
            {
                "code": "unsupported_content_type",
                "detail": "text/plain, binary body, not processed",
            }
        ]


SHELL = "<html><body><div id='app'></div></body></html>"
"""A single-page application before its scripts ran: two escalation signals fire."""
SHELL_SIGNALS = "empty SPA root #app; near-empty main content 0 characters of text"
LOADING = (
    "<html><body><main><h1>Pricing</h1><p>Plans for teams.</p>"
    f"<p>{'Every plan includes support and updates. ' * 6}</p>"
    "<span role='status' aria-busy='true'>Loading price</span></main></body></html>"
)
"""A page with static content and a price still loading: one escalation signal fires."""
RENDERED = "<html><body><main><h1>Pricing</h1><p>Team: 99 USD.</p></main></body></html>"
EMPTY = "<html><body><main></main></body></html>"
"""A render whose DOM has no content."""
ARTICLE = f"<html><body><main><h1>Intro</h1><p>{'A sentence of the intro. ' * 10}</p></main></body></html>"
"""A static page with its content: no escalation signal fires."""


def body(out_dir: Path, file: str = FILE) -> str:
    return (out_dir / file).read_text(encoding="utf-8").split("---\n", 2)[2]


AUTO = RenderMode.AUTO


class TestRender:
    def test_a_page_a_signal_fires_on_is_harvested_from_its_render(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": SHELL})
        fake_renderer.renders(URL, RENDERED)

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        assert "Team: 99 USD." in body(tmp_path)
        assert pages(tmp_path)[0]["diagnostics"] == [
            {"code": "rendered", "detail": f"{SHELL_SIGNALS}; waited for network idle"}
        ]
        assert frontmatter(tmp_path / FILE)["diagnostics"] == ["rendered"]

    def test_a_page_no_signal_fires_on_is_not_rendered(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": ARTICLE})

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        assert fake_renderer.calls == []
        assert pages(tmp_path)[0]["diagnostics"] == []

    def test_never_keeps_the_static_page_whatever_fires(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.NEVER)

        assert fake_renderer.calls == []
        assert "Plans for teams." in body(tmp_path)
        assert pages(tmp_path)[0]["diagnostics"] == []

    def test_always_renders_a_page_no_signal_fires_on(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})
        fake_renderer.renders(
            URL, RENDERED, waited_for="network still busy 10 s after load"
        )

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.ALWAYS)

        assert pages(tmp_path)[0]["diagnostics"] == [
            {
                "code": "rendered",
                "detail": "--render always; waited for network still busy 10 s after load",
            }
        ]

    def test_the_static_fetch_comes_first_and_the_render_waits_its_turn(
        self, fake_fetcher, fake_renderer, fake_clock, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": SHELL})
        fake_renderer.renders(URL, RENDERED)

        run(
            fake_fetcher,
            tmp_path,
            renderer=fake_renderer,
            render=AUTO,
            clock=fake_clock,
        )

        assert fake_fetcher.calls == [ROBOTS, URL]
        assert fake_renderer.calls == [URL]
        assert fake_clock.sleeps == [1.0, 1.0]

    def test_the_record_and_the_file_follow_the_rendered_url(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        moved = "https://example.com/docs/start"
        fake_fetcher.site(ROOT, {"/docs/intro": SHELL})
        fake_renderer.renders(URL, RENDERED, final_url=moved, status=203)

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        page = pages(tmp_path)[0]
        assert (page["final_url"], page["http_status"]) == (moved, 203)
        assert page["file"] == "example.com-docs-start.md"
        assert frontmatter(tmp_path / page["file"])["final_url"] == moved

    def test_without_chrome_the_static_content_is_kept_with_render_unavailable(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})

        run(fake_fetcher, tmp_path, render=AUTO)

        page = pages(tmp_path)[0]
        assert page["outcome"] == "harvested"
        assert page["diagnostics"] == [
            {
                "code": "render_unavailable",
                "detail": "no Chrome found; loading indicator"
                ' <span role="status" aria-busy="true">',
            }
        ]
        assert "Plans for teams." in body(tmp_path)

    def test_without_chrome_an_empty_static_page_fails(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": SHELL})

        run(fake_fetcher, tmp_path, render=AUTO)

        page = pages(tmp_path)[0]
        assert page["outcome"] == "failed"
        assert [each["code"] for each in page["diagnostics"]] == [
            "render_unavailable",
            "no_content",
        ]
        assert markdown_files(tmp_path) == []

    def test_a_chrome_that_cannot_start_keeps_the_static_content(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.fail(URL, Code.RENDER_UNAVAILABLE, "Chrome could not start: gone")

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        page = pages(tmp_path)[0]
        assert page["outcome"] == "harvested"
        assert page["diagnostics"][0]["detail"] == (
            "Chrome could not start: gone; loading indicator"
            ' <span role="status" aria-busy="true">'
        )

    def test_with_always_a_failed_render_fails_the_page_as_a_fetch_would(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.fail(URL, Code.DNS_ERROR, "net::ERR_NAME_NOT_RESOLVED at x")

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.ALWAYS)

        page = pages(tmp_path)[0]
        assert (page["outcome"], page["final_url"], page["http_status"]) == (
            "failed",
            None,
            None,
        )
        assert page["file"] is None
        assert page["diagnostics"] == [
            {"code": "dns_error", "detail": "net::ERR_NAME_NOT_RESOLVED at x"}
        ]

    def test_with_always_a_chrome_that_cannot_start_fails_the_page(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.fail(URL, Code.RENDER_UNAVAILABLE, "Chrome could not start: gone")

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.ALWAYS)

        page = pages(tmp_path)[0]
        assert (page["outcome"], page["http_status"]) == ("failed", None)
        assert page["diagnostics"] == [
            {"code": "render_unavailable", "detail": "Chrome could not start: gone"}
        ]
        assert markdown_files(tmp_path) == []

    def test_with_always_a_render_without_content_fails_the_page(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.renders(URL, EMPTY)

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.ALWAYS)

        page = pages(tmp_path)[0]
        assert page["outcome"] == "failed"
        assert [each["code"] for each in page["diagnostics"]] == [
            "rendered",
            "no_content",
        ]
        assert markdown_files(tmp_path) == []

    def test_with_always_an_error_status_in_the_render_fails_the_page(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.renders(URL, "", status=404, headers={})

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.ALWAYS)

        page = pages(tmp_path)[0]
        assert (page["outcome"], page["http_status"]) == ("failed", 404)
        assert [each["code"] for each in page["diagnostics"]] == ["http_error"]

    def test_with_always_a_challenge_in_the_render_fails_the_page(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.renders(
            URL, "<p>Checking</p>", status=403, headers={"cf-mitigated": "challenge"}
        )

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.ALWAYS)

        assert [each["code"] for each in pages(tmp_path)[0]["diagnostics"]] == [
            "challenge"
        ]

    def test_with_auto_a_failed_render_keeps_the_static_content(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.fail(URL, Code.RENDER_ERROR, "the page did not load within 45 s")

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        page = pages(tmp_path)[0]
        assert (page["outcome"], page["http_status"]) == ("harvested", 200)
        assert page["diagnostics"] == [
            {
                "code": "render_error",
                "detail": "the page did not load within 45 s; loading indicator"
                ' <span role="status" aria-busy="true">',
            }
        ]
        assert "Plans for teams." in body(tmp_path)

    def test_with_auto_a_render_failure_with_a_fetch_code_names_it(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.fail(URL, Code.DNS_ERROR, "net::ERR_NAME_NOT_RESOLVED at x")

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        [diagnostic] = pages(tmp_path)[0]["diagnostics"]
        assert diagnostic["code"] == "render_error"
        assert diagnostic["detail"].startswith(
            "dns_error: net::ERR_NAME_NOT_RESOLVED at x; loading indicator"
        )

    def test_with_auto_an_error_status_in_the_render_keeps_the_static_content(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.renders(URL, "", status=404, headers={})

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        page = pages(tmp_path)[0]
        assert (page["outcome"], page["http_status"]) == ("harvested", 200)
        [diagnostic] = page["diagnostics"]
        assert diagnostic["code"] == "render_error"
        assert diagnostic["detail"].startswith("http_error: 404 Not Found; ")

    def test_with_auto_a_challenge_in_the_render_keeps_the_static_content(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.renders(
            URL, "<p>Checking</p>", status=403, headers={"cf-mitigated": "challenge"}
        )

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        [diagnostic] = pages(tmp_path)[0]["diagnostics"]
        assert diagnostic["code"] == "render_error"
        assert diagnostic["detail"].startswith("challenge: ")

    def test_with_auto_a_failed_render_of_an_empty_static_page_fails(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": SHELL})
        fake_renderer.fail(URL, Code.RENDER_ERROR, "the page did not load within 45 s")

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        page = pages(tmp_path)[0]
        assert (page["outcome"], page["http_status"], page["file"]) == (
            "failed",
            200,
            None,
        )
        assert [each["code"] for each in page["diagnostics"]] == [
            "render_error",
            "no_content",
        ]

    def test_with_auto_a_render_without_content_keeps_the_static_content(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": LOADING})
        fake_renderer.renders(URL, EMPTY, final_url="https://example.com/moved")

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        page = pages(tmp_path)[0]
        assert (page["outcome"], page["final_url"], page["file"]) == (
            "harvested",
            URL,
            FILE,
        )
        [diagnostic] = page["diagnostics"]
        assert diagnostic["code"] == "render_error"
        assert diagnostic["detail"].startswith("no_content: ")
        assert diagnostic["detail"].endswith(
            '; loading indicator <span role="status" aria-busy="true">'
        )
        assert "Plans for teams." in body(tmp_path)

    def test_with_auto_a_render_without_content_of_an_empty_static_page_fails(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": SHELL})
        fake_renderer.renders(URL, EMPTY)

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        page = pages(tmp_path)[0]
        assert page["outcome"] == "failed"
        assert [each["code"] for each in page["diagnostics"]] == [
            "render_error",
            "no_content",
        ]
        assert markdown_files(tmp_path) == []

    def test_a_text_page_is_never_rendered_even_with_always(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.respond(text_response(URL, b"# Docs\n"))

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=RenderMode.ALWAYS)

        assert fake_renderer.calls == []
        assert frontmatter(tmp_path / FILE)["extractor"] == "passthrough(text/plain)"


class TestPoliteness:
    def test_a_url_robots_txt_disallows_is_skipped_unfetched(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.respond(
            text_response(ROBOTS, b"User-agent: *\nDisallow: /docs/\n")
        )

        run(fake_fetcher, tmp_path)

        assert pages(tmp_path) == [
            {
                "url": URL,
                "final_url": None,
                "origin": "requested",
                "outcome": "skipped",
                "http_status": None,
                "file": None,
                "diagnostics": [
                    {"code": "robots_disallowed", "detail": f"disallowed by {ROBOTS}"}
                ],
            }
        ]
        assert fake_fetcher.calls == [ROBOTS]

    def test_an_unreachable_robots_txt_fails_the_page_unfetched(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.fail(ROBOTS, Code.CONNECT_TIMEOUT, "no connection within 10 s")

        run(fake_fetcher, tmp_path)

        [page] = pages(tmp_path)
        assert (page["outcome"], page["diagnostics"]) == (
            "failed",
            [
                {
                    "code": "connect_timeout",
                    "detail": "robots.txt: no connection within 10 s",
                }
            ],
        )
        assert fake_fetcher.calls == [ROBOTS]

    def test_requests_to_one_host_start_a_second_apart(
        self, fake_fetcher, fake_clock, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE, "/other": PAGE})

        run(fake_fetcher, tmp_path, URL, "https://example.com/other", clock=fake_clock)

        assert fake_fetcher.calls == [ROBOTS, URL, "https://example.com/other"]
        assert fake_clock.sleeps == [1.0, 1.0]

    def test_the_crawl_delay_spaces_the_pages_and_their_images(
        self, fake_fetcher, fake_clock, tmp_path
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, b"User-agent: *\nCrawl-delay: 3\n"
                ),
                "/docs/intro": page_with_images(f'<img src="{DIAGRAM}">'),
                DIAGRAM: http_response(
                    DIAGRAM, PNG, headers={"content-type": "image/png"}
                ),
            },
        )

        run(fake_fetcher, tmp_path, download_images=True, clock=fake_clock)

        assert fake_fetcher.calls == [ROBOTS, URL, DIAGRAM]
        assert fake_clock.sleeps == [3.0, 3.0]


LOOKUP = (
    "https://archive.org/wayback/available?url=https%3A%2F%2Fexample.com%2Fdocs%2Fintro"
)
CAPTURE = "https://web.archive.org/web/20240712145119id_/https://example.com/docs/intro"
ARCHIVED = "<html><body><main><h1>Intro</h1><p>Archived.</p></main></body></html>"


def archive(fetcher: FakeFetcher, capture: Response | str = ARCHIVED) -> None:
    """The Wayback Machine has ``URL``'s capture of 2024-07-12, ``capture``."""
    closest = {
        "status": "200",
        "available": True,
        "url": f"http://web.archive.org/web/20240712145119/{URL}",
        "timestamp": "20240712145119",
    }
    answer = json.dumps({"url": URL, "archived_snapshots": {"closest": closest}})
    fetcher.respond(
        http_response(
            LOOKUP, answer.encode(), headers={"content-type": "application/json"}
        )
    )
    fetcher.respond(
        capture if isinstance(capture, Response) else html_response(CAPTURE, capture)
    )


class TestWayback:
    def test_a_failed_page_is_harvested_from_its_latest_capture(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        archive(fake_fetcher)

        run(fake_fetcher, tmp_path, wayback=True)

        assert pages(tmp_path) == [
            {
                "url": URL,
                "final_url": URL,
                "origin": "requested",
                "outcome": "harvested",
                "http_status": 404,
                "file": FILE,
                "diagnostics": [
                    {"code": "http_error", "detail": "Not Found"},
                    {
                        "code": "wayback",
                        "detail": f"captured 2024-07-12T14:51:19Z, {CAPTURE}",
                    },
                ],
            }
        ]
        assert body(tmp_path) == "\n# Intro\n\nArchived.\n"

    def test_its_frontmatter_says_which_capture_and_describes_the_live_site(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=410)})
        archive(fake_fetcher)

        run(fake_fetcher, tmp_path, wayback=True)

        fields = frontmatter(tmp_path / FILE)
        assert (fields["url"], fields["final_url"], fields["http_status"]) == (
            URL,
            URL,
            410,
        )
        assert fields["wayback_url"] == CAPTURE
        assert fields["captured_at"] == "2024-07-12T14:51:19Z"
        assert fields["diagnostics"] == ["http_error", "wayback"]

    def test_a_page_robots_txt_forbids_is_harvested_from_its_capture_unfetched(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.respond(text_response(ROBOTS, b"User-agent: *\nDisallow: /\n"))
        archive(fake_fetcher)

        run(fake_fetcher, tmp_path, wayback=True)

        [page] = pages(tmp_path)
        assert (page["outcome"], page["final_url"], page["http_status"]) == (
            "harvested",
            None,
            None,
        )
        assert [each["code"] for each in page["diagnostics"]] == [
            "robots_disallowed",
            "wayback",
        ]
        assert page["file"] == FILE
        assert "final_url" not in frontmatter(tmp_path / FILE)
        assert fake_fetcher.calls == [ROBOTS, LOOKUP, CAPTURE]

    def test_a_page_without_a_response_is_harvested_from_its_capture(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {})
        fake_fetcher.fail(URL, Code.DNS_ERROR, "Name or service not known")
        archive(fake_fetcher)

        run(fake_fetcher, tmp_path, wayback=True)

        [page] = pages(tmp_path)
        assert page["outcome"] == "harvested"
        assert [each["code"] for each in page["diagnostics"]] == [
            "dns_error",
            "wayback",
        ]

    def test_a_page_without_a_capture_fails_with_both_attempts(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        fake_fetcher.respond(
            http_response(
                LOOKUP,
                b'{"url": "x", "archived_snapshots": {}}',
                headers={"content-type": "application/json"},
            )
        )

        run(fake_fetcher, tmp_path, wayback=True)

        [page] = pages(tmp_path)
        assert (page["outcome"], page["http_status"], page["file"]) == (
            "failed",
            404,
            None,
        )
        assert page["diagnostics"] == [
            {"code": "http_error", "detail": "Not Found"},
            {
                "code": "wayback_unavailable",
                "detail": "no capture in the Wayback Machine",
            },
        ]

    def test_a_page_robots_txt_forbids_without_a_capture_fails(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.respond(text_response(ROBOTS, b"User-agent: *\nDisallow: /\n"))
        fake_fetcher.fail(LOOKUP, Code.CONNECT_TIMEOUT, "no connection within 10 s")

        run(fake_fetcher, tmp_path, wayback=True)

        [page] = pages(tmp_path)
        assert page["outcome"] == "failed"
        assert page["diagnostics"][1] == {
            "code": "wayback_unavailable",
            "detail": "archive.org lookup: connect_timeout: no connection within 10 s",
        }

    @pytest.mark.parametrize(
        "response",
        [
            http_response(
                URL, b"%PDF-1.7", headers={"content-type": "application/pdf"}
            ),
            html_response(URL, PAGE),
            html_response(URL, page_with_images(f'<img src="{DIAGRAM}">')),
        ],
        ids=["skipped as unsupported", "harvested", "harvested with diagnostics"],
    )
    def test_other_pages_are_not_looked_up(self, fake_fetcher, tmp_path, response):
        missing = html_response(DIAGRAM, NOT_FOUND, status=404)
        fake_fetcher.site(ROOT, {"/docs/intro": response, DIAGRAM: missing})

        run(fake_fetcher, tmp_path, wayback=True, download_images=True)

        assert LOOKUP not in fake_fetcher.calls

    def test_without_the_option_no_page_is_looked_up(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})

        run(fake_fetcher, tmp_path)

        assert [each["code"] for each in pages(tmp_path)[0]["diagnostics"]] == [
            "http_error"
        ]
        assert fake_fetcher.calls == [ROBOTS, URL]

    def test_a_capture_without_content_fails_the_page_and_leaves_no_file(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        archive(fake_fetcher, EMPTY)

        run(fake_fetcher, tmp_path, wayback=True)

        [page] = pages(tmp_path)
        assert (page["outcome"], page["file"]) == ("failed", None)
        assert page["diagnostics"][1]["code"] == "wayback_unavailable"
        assert page["diagnostics"][1]["detail"].startswith(
            f"capture {CAPTURE}: no_content: "
        )
        assert sorted(path.name for path in tmp_path.iterdir()) == ["manifest.json"]

    def test_the_images_of_a_capture_are_downloaded_in_archive_orgs_turn(
        self, fake_fetcher, fake_clock, tmp_path
    ):
        image = "https://web.archive.org/web/20240712145119id_/https://example.com/docs/i/x.png"
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        archive(fake_fetcher, page_with_images('<img src="i/x.png">'))
        fake_fetcher.respond(
            http_response(image, PNG, headers={"content-type": "image/png"})
        )

        run(
            fake_fetcher, tmp_path, wayback=True, download_images=True, clock=fake_clock
        )

        assert fake_fetcher.calls == [ROBOTS, URL, LOOKUP, CAPTURE, image]
        assert fake_clock.sleeps == [1.0, 3.0, 3.0]
        assert f'"{image}")' in body(tmp_path)

    def test_a_capture_is_never_rendered(self, fake_fetcher, fake_renderer, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        archive(fake_fetcher, SHELL.replace("</div>", "Archived app</div>"))

        run(fake_fetcher, tmp_path, wayback=True, renderer=fake_renderer, render=AUTO)

        assert pages(tmp_path)[0]["outcome"] == "harvested"
        assert fake_renderer.calls == []

    def test_a_text_capture_is_kept_as_served(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        archive(fake_fetcher, text_response(CAPTURE, b"# Archived\r\n"))

        run(fake_fetcher, tmp_path, wayback=True)

        assert body(tmp_path) == "\n# Archived\n"
        assert frontmatter(tmp_path / FILE)["extractor"] == "passthrough(text/plain)"

    def test_a_page_a_render_fails_is_harvested_from_its_capture(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})
        fake_renderer.fail(URL, Code.RENDER_ERROR, "Timeout 45000 ms exceeded")
        archive(fake_fetcher)

        run(
            fake_fetcher,
            tmp_path,
            wayback=True,
            renderer=fake_renderer,
            render=RenderMode.ALWAYS,
        )

        [page] = pages(tmp_path)
        assert page["outcome"] == "harvested"
        assert [each["code"] for each in page["diagnostics"]] == [
            "render_error",
            "wayback",
        ]

    def test_the_relative_links_of_a_capture_stay_in_the_archive(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        archive(
            fake_fetcher,
            "<html><body><main><h1>Intro</h1><p><a href='next'>Next</a>,"
            " <a href='/blog/'>Blog</a>, <a href='https://other.example/'>Other</a>"
            "</p></main></body></html>",
        )

        run(fake_fetcher, tmp_path, wayback=True)

        assert body(tmp_path) == (
            "\n# Intro\n\n"
            "[Next](https://web.archive.org/web/20240712145119id_/https://example.com/docs/next),"
            " [Blog](https://web.archive.org/web/20240712145119id_/https://example.com/blog/),"
            " [Other](https://other.example/)\n"
        )
