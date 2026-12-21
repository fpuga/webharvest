import dataclasses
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
from tests.helpers import html_response, text_response
from webharvest.crawl import Crawl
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

    def test_a_second_run_into_the_same_directory_fails_before_any_fetch(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})
        run(fake_fetcher, tmp_path, URL)
        fetches = len(fake_fetcher.calls)
        earlier = manifest(tmp_path)

        with pytest.raises(OutputDirError, match="is not empty"):
            run(fake_fetcher, tmp_path, URL)

        assert len(fake_fetcher.calls) == fetches
        assert manifest(tmp_path) == earlier

    def test_a_crawl_into_a_directory_that_is_not_empty_fails_before_any_fetch(
        self, fake_fetcher, tmp_path
    ):
        (tmp_path / ".hidden").write_bytes(b"")

        with pytest.raises(OutputDirError, match="is not empty"):
            run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert fake_fetcher.calls == []


DOCS = "https://example.com/docs/"


def linking(*hrefs: str, frames: tuple[str, ...] = ()) -> str:
    """A page with content that links to ``hrefs`` and embeds ``frames``."""
    links = "".join(f"<a href='{href}'>{href}</a>" for href in hrefs)
    iframes = "".join(f"<iframe src='{src}'></iframe>" for src in frames)
    return f"<html><body><main><h1>Docs</h1><p>Text.</p>{links}{iframes}</main></body></html>"


def outcomes(out_dir) -> list[tuple[str, str, str, list[str]]]:
    return [
        (
            record["url"],
            record["origin"],
            record["outcome"],
            [diagnostic["code"] for diagnostic in record["diagnostics"]],
        )
        for record in pages(out_dir)
    ]


class TestCrawl:
    def test_harvests_the_seed_and_the_pages_it_links_to_in_scope(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/docs/": linking("intro.html", "/blog/", "https://other.org/docs/"),
                "/docs/intro.html": PAGE,
            },
        )

        returned = run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert outcomes(tmp_path) == [
            (DOCS, "requested", "harvested", []),
            (f"{DOCS}intro.html", "link", "harvested", []),
        ]
        assert manifest(tmp_path)["run"]["command"] == "crawl"
        assert returned.run.command == "crawl"

    def test_page_follows_no_link_and_reads_no_sitemap(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/": linking("intro.html")})

        run(fake_fetcher, tmp_path, DOCS)

        assert fake_fetcher.calls == [ROBOTS, DOCS]
        assert manifest(tmp_path)["run"]["command"] == "page"

    def test_visits_breadth_first_frames_before_links(self, fake_fetcher, tmp_path):
        fake_fetcher.site(
            ROOT,
            {
                "/docs/": linking("a/", "b/", frames=("nav.html",)),
                "/docs/nav.html": linking("nav-child/"),
                "/docs/a/": linking("/docs/a-child/"),
                "/docs/b/": PAGE,
                "/docs/nav-child/": PAGE,
                "/docs/a-child/": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert [(url, origin) for url, origin, _, _ in outcomes(tmp_path)] == [
            (DOCS, "requested"),
            (f"{DOCS}nav.html", "iframe"),
            (f"{DOCS}a/", "link"),
            (f"{DOCS}b/", "link"),
            (f"{DOCS}nav-child/", "link"),
            (f"{DOCS}a-child/", "link"),
        ]

    def test_the_seed_and_the_discovered_urls_are_normalised(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/docs/": linking("intro.html#top", "INTRO.html"),
                "/docs/intro.html": PAGE,
            },
        )
        fake_fetcher.respond(
            dataclasses.replace(
                html_response("https://example.com/docs/INTRO.html", PAGE, status=404)
            )
        )

        run(fake_fetcher, tmp_path, "HTTPS://Example.COM/docs/#start", crawl=Crawl())

        assert [url for url, _, _, _ in outcomes(tmp_path)] == [
            DOCS,
            f"{DOCS}intro.html",
            f"{DOCS}INTRO.html",
        ]

    def test_the_scope_is_around_the_seeds_final_url(self, fake_fetcher, tmp_path):
        latest = "https://example.com/en/latest/"
        fake_fetcher.site(
            ROOT,
            {
                "/": dataclasses.replace(
                    html_response(ROOT, linking("guide/", "/en/old/")), final_url=latest
                ),
                "/en/latest/guide/": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, ROOT, crawl=Crawl())

        assert [url for url, _, _, _ in outcomes(tmp_path)] == [ROOT, f"{latest}guide/"]

    def test_a_prefix_replaces_the_scope_and_the_seed_is_harvested_outside_it(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(
            ROOT,
            {"/docs/": linking("/api/ref.html", "intro.html"), "/api/ref.html": PAGE},
        )

        run(
            fake_fetcher, tmp_path, DOCS, crawl=Crawl(prefix="https://example.com/api/")
        )

        assert [(url, outcome) for url, _, outcome, _ in outcomes(tmp_path)] == [
            (DOCS, "harvested"),
            ("https://example.com/api/ref.html", "harvested"),
        ]

    def test_past_max_pages_the_rest_of_the_queue_is_skipped_unfetched(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(
            ROOT,
            {"/docs/": linking("a.html", "b.html", "c.html"), "/docs/a.html": PAGE},
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl(max_pages=2))

        assert outcomes(tmp_path)[2:] == [
            (f"{DOCS}b.html", "link", "skipped", ["max_pages_reached"]),
            (f"{DOCS}c.html", "link", "skipped", ["max_pages_reached"]),
        ]
        assert pages(tmp_path)[2]["diagnostics"][0]["detail"] == (
            "2 pages fetched (--max-pages 2)"
        )
        assert f"{DOCS}b.html" not in fake_fetcher.calls

    def test_failed_pages_count_and_pages_robots_txt_forbids_do_not(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, b"User-agent: *\nDisallow: /docs/private/\n"
                ),
                "/docs/": linking("private/", "gone.html", "a.html", "b.html"),
                "/docs/gone.html": html_response(f"{DOCS}gone.html", PAGE, status=404),
                "/docs/a.html": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl(max_pages=3))

        assert outcomes(tmp_path) == [
            (DOCS, "requested", "harvested", []),
            (f"{DOCS}private/", "link", "skipped", ["robots_disallowed"]),
            (f"{DOCS}gone.html", "link", "failed", ["http_error"]),
            (f"{DOCS}a.html", "link", "harvested", []),
            (f"{DOCS}b.html", "link", "skipped", ["max_pages_reached"]),
        ]

    def test_documents_are_recorded_unfetched_and_resources_dropped(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(
            ROOT, {"/docs/": linking("manual.pdf", "logo.png", "site.css")}
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl(max_pages=1))

        assert outcomes(tmp_path)[1:] == [
            (f"{DOCS}manual.pdf", "link", "skipped", ["unsupported_content_type"])
        ]
        assert pages(tmp_path)[1]["diagnostics"][0]["detail"] == (
            "application/pdf by its extension, not fetched"
        )
        assert fake_fetcher.calls == [ROBOTS, DOCS, f"{ROOT}sitemap.xml"]

    def test_a_discovered_url_that_ends_at_a_harvested_page_is_a_duplicate(
        self, fake_fetcher, tmp_path
    ):
        old = f"{DOCS}old.html"
        fake_fetcher.site(
            ROOT,
            {
                "/docs/": linking("old.html"),
                "/docs/old.html": dataclasses.replace(
                    html_response(old, PAGE), final_url=DOCS
                ),
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert pages(tmp_path)[1] == {
            "url": old,
            "final_url": DOCS,
            "origin": "link",
            "outcome": "skipped",
            "http_status": 200,
            "file": None,
            "diagnostics": [
                {"code": "duplicate", "detail": f"same final URL as {DOCS}"}
            ],
        }
        assert markdown_files(tmp_path) == ["example.com-docs.md"]

    def test_a_page_redirected_out_of_scope_is_harvested_its_links_kept_in_scope(
        self, fake_fetcher, tmp_path
    ):
        moved = "https://example.com/elsewhere/page.html"
        fake_fetcher.site(
            ROOT,
            {
                "/docs/": linking("moved.html"),
                "/docs/moved.html": dataclasses.replace(
                    html_response(
                        f"{DOCS}moved.html", linking("sibling.html", "/docs/back.html")
                    ),
                    final_url=moved,
                ),
                "/docs/back.html": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert [(url, outcome) for url, _, outcome, _ in outcomes(tmp_path)] == [
            (DOCS, "harvested"),
            (f"{DOCS}moved.html", "harvested"),
            (f"{DOCS}back.html", "harvested"),
        ]
