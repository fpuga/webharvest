import json
from urllib.parse import quote

import pytest

from tests.fakes import NOT_FOUND, FakeFetcher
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
    body,
    frontmatter,
    page_with_images,
    pages,
    run,
)
from tests.helpers import html_response, http_response, text_response
from webharvest.crawl import Crawl
from webharvest.diagnostics import Code
from webharvest.fetch import Response
from webharvest.render import RenderMode


pytestmark = pytest.mark.integration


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


class TestWaybackInACrawl:
    def test_nothing_is_discovered_from_a_capture(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": html_response(URL, PAGE, status=404)})
        archive(
            fake_fetcher,
            "<html><body><main><h1>Intro</h1><p>Archived.</p>"
            f"<a href='{URL}/child'>Child</a><a href='child'>Child</a></main></body></html>",
        )

        run(fake_fetcher, tmp_path, wayback=True, crawl=Crawl())

        assert [page["url"] for page in pages(tmp_path)] == [URL]
        assert pages(tmp_path)[0]["outcome"] == "harvested"

    def test_a_discovered_page_robots_txt_forbids_without_a_capture_fails(
        self, fake_fetcher, tmp_path
    ):
        private = f"{URL}/private"
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, b"User-agent: *\nDisallow: /docs/intro/private\n"
                ),
                "/docs/intro": f"<html><body><main><p>Intro.</p><a href='{private}'>P</a>"
                "</main></body></html>",
            },
        )
        fake_fetcher.fail(
            f"https://archive.org/wayback/available?url={quote(private, safe='')}",
            Code.CONNECT_TIMEOUT,
            "no connection within 10 s",
        )

        run(fake_fetcher, tmp_path, wayback=True, crawl=Crawl())

        assert [
            (page["origin"], page["outcome"], [d["code"] for d in page["diagnostics"]])
            for page in pages(tmp_path)
        ] == [
            ("requested", "harvested", []),
            ("link", "failed", ["robots_disallowed", "wayback_unavailable"]),
        ]
        assert private not in fake_fetcher.calls
