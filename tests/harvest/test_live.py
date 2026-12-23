import dataclasses
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pytest

from tests.harvest.helpers import (
    AUTO,
    DIAGRAM,
    EMPTY,
    FILE,
    PAGE,
    PNG,
    ROBOTS,
    ROOT,
    SHELL,
    URL,
    WEBHARVEST,
    body,
    frontmatter,
    markdown_files,
    page_with_images,
    pages,
    run,
)
from tests.helpers import (
    challenge_response,
    html_response,
    http_response,
    load_fixture,
    text_response,
)
from webharvest.crawl import Crawl
from webharvest.diagnostics import Code
from webharvest.extract import DEFAULT_EXTRACTOR
from webharvest.harvest import content as harvest_content
from webharvest.main_content import MainContent
from webharvest.render import RenderMode


pytestmark = pytest.mark.integration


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
        # harvest has no extractor parameter: swap the default one.
        fake_converter.fail("markdownify: too deep")
        extractor = dataclasses.replace(DEFAULT_EXTRACTOR, converter=fake_converter)
        monkeypatch.setattr(harvest_content, "DEFAULT_EXTRACTOR", extractor)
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
        monkeypatch.setattr(harvest_content, "DEFAULT_EXTRACTOR", extractor)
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
DATA_PNG = "data:image/png;base64,iVBORw0KGgo="


def body_of(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("---\n", 2)[2]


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
        monkeypatch.setattr(harvest_content, "DEFAULT_EXTRACTOR", extractor)
        fake_fetcher.site(
            ROOT, {"/docs/intro": page_with_images(f'<img src="{DATA_PNG}">')}
        )

        run(fake_fetcher, tmp_path)

        assert pages(tmp_path)[0]["outcome"] == "failed"
        assert sorted(path.name for path in tmp_path.iterdir()) == ["manifest.json"]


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


SHELL_SIGNALS = "empty SPA root #app; near-empty main content 0 characters of text"
LOADING = (
    "<html><body><main><h1>Pricing</h1><p>Plans for teams.</p>"
    f"<p>{'Every plan includes support and updates. ' * 6}</p>"
    "<span role='status' aria-busy='true'>Loading price</span></main></body></html>"
)
"""A page with static content and a price still loading: one escalation signal fires."""
RENDERED = "<html><body><main><h1>Pricing</h1><p>Team: 99 USD.</p></main></body></html>"
ARTICLE = f"<html><body><main><h1>Intro</h1><p>{'A sentence of the intro. ' * 10}</p></main></body></html>"
"""A static page with its content: no escalation signal fires."""
BUSY_OUTSIDE_MAIN = ARTICLE.replace(
    "</main>", "</main><span role='status' aria-busy='true'>Loading</span>"
)
"""A loading indicator outside the main element: it fires only if the body is read."""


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

    def test_a_page_served_inside_noscript_is_harvested_whole_without_a_render(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        # A Discourse thread, whose render lacks the text of the last posts.
        thread = load_fixture("noscript-content", "discourse-thread.html")
        fake_fetcher.site(ROOT, {"/docs/intro": thread})
        fake_renderer.renders(URL, RENDERED)

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        assert fake_renderer.calls == []
        assert pages(tmp_path)[0]["diagnostics"] == []
        markdown = body(tmp_path)
        assert "Is there a way to set the reasoning level" in markdown
        assert "* Give the subagent only the tools that read and search." in markdown
        assert "has no effect with a personal account." in markdown

    def test_a_page_whose_noscript_asks_for_javascript_is_rendered(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        shell = "<body><noscript>Enable JavaScript to run this app.</noscript></body>"
        fake_fetcher.site(ROOT, {"/docs/intro": shell})
        fake_renderer.renders(URL, RENDERED)

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        assert "Team: 99 USD." in body(tmp_path)

    def test_a_signal_outside_the_main_content_does_not_fire(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": BUSY_OUTSIDE_MAIN})

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        assert fake_renderer.calls == []

    def test_the_signals_look_at_the_main_content_of_the_harvests_extractor(
        self, fake_fetcher, fake_renderer, tmp_path, monkeypatch
    ):
        whole_body = MainContent(selectors=(), min_text_share=0.0)
        extractor = dataclasses.replace(DEFAULT_EXTRACTOR, main_content=whole_body)
        monkeypatch.setattr(harvest_content, "DEFAULT_EXTRACTOR", extractor)
        fake_fetcher.site(ROOT, {"/docs/intro": BUSY_OUTSIDE_MAIN})
        fake_renderer.renders(URL, RENDERED)

        run(fake_fetcher, tmp_path, renderer=fake_renderer, render=AUTO)

        assert fake_renderer.calls == [URL]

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


DOCS = "https://example.com/docs/"


class TestDiscovery:
    def test_links_are_read_from_the_rendered_dom_after_a_render(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/": SHELL, "/docs/js.html": ARTICLE})
        fake_renderer.renders(
            DOCS,
            "<html><body><main><h1>App</h1><p>Rendered.</p>"
            "<a href='js.html'>JS</a></main></body></html>",
        )

        run(
            fake_fetcher,
            tmp_path,
            DOCS,
            renderer=fake_renderer,
            render=AUTO,
            crawl=Crawl(),
        )

        assert [page["url"] for page in pages(tmp_path)] == [DOCS, f"{DOCS}js.html"]

    def test_under_auto_a_failed_render_leaves_the_static_dom_to_discover_from(
        self, fake_fetcher, fake_renderer, tmp_path
    ):
        static = (
            "<html><body><div id='app'></div><nav><a href='static.html'>S</a></nav>"
            "</body></html>"
        )
        fake_fetcher.site(ROOT, {"/docs/": static, "/docs/static.html": ARTICLE})
        fake_renderer.fail(DOCS, Code.READ_TIMEOUT)

        run(
            fake_fetcher,
            tmp_path,
            DOCS,
            renderer=fake_renderer,
            render=AUTO,
            crawl=Crawl(),
        )

        assert [page["url"] for page in pages(tmp_path)][1:] == [f"{DOCS}static.html"]

    def test_a_discovered_text_page_is_harvested_and_is_a_leaf(
        self, fake_fetcher, tmp_path
    ):
        notes = f"{DOCS}notes.txt"
        fake_fetcher.site(
            ROOT,
            {
                "/docs/": "<html><body><main><p>Docs.</p><a href='notes.txt'>N</a>"
                "</main></body></html>",
                "/docs/notes.txt": text_response(
                    notes, b"# Notes\n\n[More](more.html) <a href='other.html'>x</a>\n"
                ),
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert [(page["url"], page["outcome"]) for page in pages(tmp_path)] == [
            (DOCS, "harvested"),
            (notes, "harvested"),
        ]

    def test_links_are_read_as_the_page_wrote_them_before_the_pre_pass(
        self, fake_fetcher, tmp_path
    ):
        # The pre-pass would make the in-page link absolute against the page,
        # even under a <base>; a browser, and discovery, use the <base>.
        fake_fetcher.site(
            ROOT,
            {
                "/docs/": "<html><head><base href='https://example.com/docs/v2/'></head>"
                "<body><main><p>Docs.</p><a href='a.html'>A</a></main></body></html>",
                "/docs/v2/a.html": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert [page["url"] for page in pages(tmp_path)] == [DOCS, f"{DOCS}v2/a.html"]
