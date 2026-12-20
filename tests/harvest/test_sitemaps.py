import dataclasses
import logging

import pytest

from tests.harvest.helpers import PAGE, ROBOTS, ROOT, pages, run
from tests.helpers import (
    challenge_response,
    html_response,
    http_response,
    text_response,
)
from webharvest.crawl import Crawl
from webharvest.diagnostics import Code
from webharvest.harvest import sitemaps


pytestmark = pytest.mark.integration

DOCS = "https://example.com/docs/"
SITEMAP = f"{ROOT}sitemap.xml"


def urlset(*urls: str) -> str:
    entries = "".join(f"<url><loc>{url}</loc></url>" for url in urls)
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'


def index(*urls: str) -> str:
    entries = "".join(f"<sitemap><loc>{url}</loc></sitemap>" for url in urls)
    return f"<sitemapindex>{entries}</sitemapindex>"


def xml(url: str, body: str):
    return http_response(
        url, body.encode(), headers={"content-type": "application/xml"}
    )


def listed(out_dir) -> list[tuple[str, str]]:
    return [(record["url"], record["origin"]) for record in pages(out_dir)]


class TestSitemaps:
    def test_its_pages_in_scope_come_after_the_seeds_links(
        self, fake_fetcher, tmp_path
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/sitemap.xml": xml(
                    SITEMAP, urlset(f"{DOCS}b.html", f"{ROOT}blog/", f"{DOCS}a.html")
                ),
                "/docs/": "<html><body><main><a href='a.html'>A</a></main></body></html>",
                "/docs/a.html": PAGE,
                "/docs/b.html": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert listed(tmp_path) == [
            (DOCS, "requested"),
            (f"{DOCS}a.html", "link"),
            (f"{DOCS}b.html", "sitemap"),
        ]

    def test_an_index_gives_only_the_children_that_may_list_the_scope(
        self, fake_fetcher, tmp_path
    ):
        docs_sitemap = f"{DOCS}sitemap.xml"
        fake_fetcher.site(
            ROOT,
            {
                "/sitemap.xml": xml(
                    SITEMAP,
                    index(
                        f"{ROOT}blog/sitemap.xml", docs_sitemap, f"{ROOT}sitemap-1.xml"
                    ),
                ),
                "/docs/sitemap.xml": xml(docs_sitemap, urlset(f"{DOCS}a.html")),
                "/sitemap-1.xml": xml(f"{ROOT}sitemap-1.xml", urlset(f"{DOCS}b.html")),
                "/docs/": PAGE,
                "/docs/a.html": PAGE,
                "/docs/b.html": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert f"{ROOT}blog/sitemap.xml" not in fake_fetcher.calls
        assert listed(tmp_path)[1:] == [
            (f"{DOCS}a.html", "sitemap"),
            (f"{DOCS}b.html", "sitemap"),
        ]

    def test_the_sitemaps_of_robots_txt_are_read_after_the_hosts_own(
        self, fake_fetcher, tmp_path
    ):
        listed_in_robots = f"{ROOT}docs-sitemap.xml"
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, f"Sitemap: {listed_in_robots}\n".encode()
                ),
                "/sitemap.xml": xml(SITEMAP, urlset(f"{DOCS}a.html")),
                "/docs-sitemap.xml": xml(listed_in_robots, urlset(f"{DOCS}b.html")),
                "/docs/": PAGE,
                "/docs/a.html": PAGE,
                "/docs/b.html": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert [url for url, _ in listed(tmp_path)] == [
            DOCS,
            f"{DOCS}a.html",
            f"{DOCS}b.html",
        ]

    def test_the_sitemaps_are_of_the_host_of_the_seeds_final_url(
        self, fake_fetcher, tmp_path
    ):
        moved = "https://docs.example.org/"
        fake_fetcher.site(
            ROOT,
            {"/docs/": dataclasses.replace(html_response(DOCS, PAGE), final_url=moved)},
        )
        fake_fetcher.site(
            moved,
            {
                "/sitemap.xml": xml(f"{moved}sitemap.xml", urlset(f"{moved}a.html")),
                "/a.html": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert listed(tmp_path) == [(DOCS, "requested"), (f"{moved}a.html", "sitemap")]

    @pytest.mark.parametrize(
        "case",
        [
            (lambda: html_response(SITEMAP, "<p>Gone</p>", status=404), "HTTP 404"),
            (
                lambda: challenge_response(SITEMAP, "cloudflare"),
                "challenge: Cloudflare",
            ),
            (
                lambda: html_response(SITEMAP, "<html><body>Hi</body></html>"),
                "not a sitemap: <html>",
            ),
            (lambda: Code.DNS_ERROR, "dns_error: fake failure"),
        ],
        ids=["an error status", "a challenge", "not a sitemap", "no response"],
    )
    def test_one_that_cannot_be_read_is_an_info_log_and_no_record(
        self, fake_fetcher, tmp_path, caplog, case
    ):
        answer, logged = case
        fake_fetcher.site(ROOT, {"/docs/": PAGE})
        if (value := answer()) is Code.DNS_ERROR:
            fake_fetcher.fail(SITEMAP, Code.DNS_ERROR)
        else:
            fake_fetcher.respond(value)

        with caplog.at_level(logging.INFO, logger="webharvest"):
            run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert listed(tmp_path) == [(DOCS, "requested")]
        assert f"sitemap {SITEMAP} not read: {logged}" in caplog.text

    def test_one_robots_txt_forbids_is_not_fetched(
        self, fake_fetcher, tmp_path, caplog
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, b"User-agent: *\nDisallow: /sitemap\n"
                ),
                "/docs/": PAGE,
            },
        )

        with caplog.at_level(logging.INFO, logger="webharvest"):
            run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert SITEMAP not in fake_fetcher.calls
        assert f"sitemap {SITEMAP} not read: disallowed by {ROBOTS}" in caplog.text

    def test_an_invalid_url_in_robots_txt_is_not_fetched(
        self, fake_fetcher, tmp_path, caplog
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, b"Sitemap: https://exa\x01mple.com/s.xml\n"
                ),
                "/docs/": PAGE,
            },
        )

        with caplog.at_level(logging.INFO, logger="webharvest"):
            run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert "not read: Invalid non-printable ASCII character" in caplog.text

    def test_an_unparsable_url_in_robots_txt_is_not_fetched(
        self, fake_fetcher, tmp_path, caplog
    ):
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, b"Sitemap: https://[example.com/s.xml\n"
                ),
                "/docs/": PAGE,
            },
        )

        with caplog.at_level(logging.INFO, logger="webharvest"):
            run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert "sitemap https://[example.com/s.xml not read" in caplog.text

    def test_variants_of_one_sitemap_url_are_read_once(self, fake_fetcher, tmp_path):
        fake_fetcher.site(
            ROOT,
            {
                "/robots.txt": text_response(
                    ROBOTS, b"Sitemap: HTTPS://Example.com:443/sitemap.xml#x\n"
                ),
                "/sitemap.xml": xml(SITEMAP, urlset()),
                "/docs/": PAGE,
            },
        )

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert [url for url in fake_fetcher.calls if "sitemap" in url] == [SITEMAP]

    def test_at_most_max_sitemaps_are_read(
        self, fake_fetcher, tmp_path, caplog, monkeypatch
    ):
        monkeypatch.setattr(sitemaps, "MAX_SITEMAPS", 2)
        children = [f"{ROOT}sitemap-{number}.xml" for number in range(3)]
        fake_fetcher.site(
            ROOT, {"/sitemap.xml": xml(SITEMAP, index(*children)), "/docs/": PAGE}
        )
        fake_fetcher.respond(xml(children[0], urlset()))

        with caplog.at_level(logging.INFO, logger="webharvest"):
            run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert children[1] not in fake_fetcher.calls
        assert "2 sitemaps read; 2 more not read" in caplog.text

    def test_a_seed_without_a_response_still_reads_them(self, fake_fetcher, tmp_path):
        fake_fetcher.site(
            ROOT,
            {
                "/sitemap.xml": xml(SITEMAP, urlset(f"{DOCS}a.html")),
                "/docs/a.html": PAGE,
            },
        )
        fake_fetcher.fail(DOCS, Code.CONNECTION_ERROR)

        run(fake_fetcher, tmp_path, DOCS, crawl=Crawl())

        assert listed(tmp_path) == [(DOCS, "requested"), (f"{DOCS}a.html", "sitemap")]
