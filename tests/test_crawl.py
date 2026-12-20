from dataclasses import replace

import pytest

from webharvest.crawl import Crawl, CrawlFrontier, CrawlScope, Frontier, QueuedUrl
from webharvest.diagnostics import Code, Diagnostic
from webharvest.discover import DiscoveredUrl
from webharvest.manifest import Origin, Outcome, PageRecord


pytestmark = pytest.mark.unit

SEED = "https://docs.a.org/guide/"


def _record(
    queued: QueuedUrl,
    final_url: str | None = None,
    outcome: Outcome = Outcome.HARVESTED,
) -> PageRecord:
    return PageRecord(
        url=queued.url,
        final_url=final_url or queued.url,
        origin=queued.origin,
        outcome=outcome,
        http_status=200,
        file=None,
        diagnostics=(),
    )


def _no_sitemaps(root: str, scope: CrawlScope) -> tuple[str, ...]:  # noqa: ARG001
    return ()


def _link(url: str) -> DiscoveredUrl:
    return DiscoveredUrl(url, Origin.LINK)


def _crawl(
    frontier: Frontier,
    pages: dict[str, tuple[str, ...]],
    final: dict[str, str] | None = None,
) -> list[QueuedUrl]:
    """Visit every URL the frontier yields; ``pages`` says what each one links to."""
    visited = []
    for queued in frontier:
        visited.append(queued)
        if queued.skip is not None:
            continue
        final_url = (final or {}).get(queued.url, queued.url)
        found = tuple(_link(url) for url in pages.get(queued.url, ()))
        frontier.visited(_record(queued, final_url), fetched=True, found=found)
    return visited


def _urls(visited: list[QueuedUrl]) -> list[str]:
    return [queued.url for queued in visited if queued.skip is None]


class TestCrawlScope:
    @pytest.mark.parametrize(
        ("url", "host", "path"),
        [
            ("https://docs.a.org/guide/", "docs.a.org", "/guide/"),
            ("https://docs.a.org/help/webframe.html", "docs.a.org", "/help/"),
            ("https://docs.a.org/sdc", "docs.a.org", "/sdc/"),
            ("https://docs.a.org", "docs.a.org", "/"),
            ("HTTPS://Docs.A.org:443/Guide/#x", "docs.a.org", "/Guide/"),
            ("https://a.org:8443/x/y.php?q=1", "a.org:8443", "/x/"),
        ],
        ids=[
            "a directory",
            "a file: its directory",
            "a path without extension: itself as a directory",
            "the root",
            "normalised",
            "a port and a query",
        ],
    )
    def test_of_a_url(self, url, host, path):
        assert CrawlScope.of(url) == CrawlScope(host, path)

    @pytest.mark.parametrize(
        "url",
        [
            "https://docs.a.org/sdc",
            "https://docs.a.org/sdc/",
            "https://docs.a.org/sdc/install/step.html",
            "http://docs.a.org/sdc/x",
            "https://DOCS.a.org:443/sdc/x#y",
            "https://docs.a.org/sdc/x?y=1",
        ],
        ids=[
            "the directory without its slash",
            "the directory",
            "deeper",
            "another scheme",
            "not normalised",
            "a query",
        ],
    )
    def test_contains(self, url):
        assert CrawlScope("docs.a.org", "/sdc/").contains(url)

    @pytest.mark.parametrize(
        "url",
        [
            "https://docs.a.org/sdc16/x",
            "https://docs.a.org/",
            "https://docs.a.org/SDC/x",
            "https://www.a.org/sdc/x",
            "https://docs.a.org:8443/sdc/x",
        ],
        ids=[
            "a string prefix, not a whole segment",
            "the parent",
            "another case in the path",
            "another host",
            "another port",
        ],
    )
    def test_does_not_contain(self, url):
        assert not CrawlScope("docs.a.org", "/sdc/").contains(url)

    def test_the_root_contains_the_whole_host(self):
        assert CrawlScope("a.org", "/").contains("https://a.org/any/thing")

    @pytest.mark.parametrize(
        ("sitemap", "listed"),
        [
            ("https://a.org/sitemap-1.xml", True),
            ("https://a.org/docs/sitemap.xml", True),
            ("https://a.org/docs/sdc/v2/sitemap.xml", True),
            ("https://a.org/blog/sitemap.xml", False),
            ("https://a.org/docs/other/sitemap.xml", False),
            ("https://b.org/sitemap.xml", False),
        ],
        ids=[
            "the root's: contains the scope",
            "a parent's: contains the scope",
            "within the scope",
            "a sibling tree's",
            "a sibling directory's",
            "another host's",
        ],
    )
    def test_may_list_a_child_sitemap(self, sitemap, listed):
        assert CrawlScope("a.org", "/docs/sdc/").may_list(sitemap) is listed


class TestFrontierOfRequestedUrls:
    def test_yields_each_requested_url_once_in_order(self):
        frontier = Frontier(["https://a.org/b", "https://a.org/a", "https://a.org/b"])

        assert list(frontier) == [
            QueuedUrl("https://a.org/b", Origin.REQUESTED),
            QueuedUrl("https://a.org/a", Origin.REQUESTED),
        ]

    def test_without_a_crawl_discovers_nothing(self):
        frontier = Frontier([SEED])

        visited = _crawl(frontier, {SEED: (f"{SEED}a.html",)})

        assert _urls(visited) == [SEED]

    def test_without_a_crawl_keeps_urls_as_given(self):
        frontier = Frontier(["HTTPS://A.org/x#y"])

        assert [queued.url for queued in frontier] == ["HTTPS://A.org/x#y"]

    def test_without_a_crawl_two_urls_ending_in_one_place_are_no_duplicates(self):
        frontier = Frontier(["https://a.org/x", "https://a.org/y"])
        first, second = list(frontier)

        frontier.visited(_record(first, "https://a.org/z"), fetched=True)

        assert frontier.duplicate_of(second, "https://a.org/z") is None


class TestFrontierOfACrawl:
    def test_the_seed_is_normalised(self):
        frontier = CrawlFrontier(
            "HTTPS://Docs.A.org/guide/#top", Crawl(), sitemaps=_no_sitemaps
        )

        assert next(iter(frontier)) == QueuedUrl(SEED, Origin.REQUESTED)

    def test_visits_breadth_first(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        pages = {
            SEED: (f"{SEED}a/", f"{SEED}b/"),
            f"{SEED}a/": (f"{SEED}a/deep/",),
            f"{SEED}b/": (f"{SEED}b/deep/",),
        }

        assert _urls(_crawl(frontier, pages)) == [
            SEED,
            f"{SEED}a/",
            f"{SEED}b/",
            f"{SEED}a/deep/",
            f"{SEED}b/deep/",
        ]

    def test_a_discovered_url_keeps_its_origin(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        seed = next(iter(frontier))
        frontier.visited(
            _record(seed),
            fetched=True,
            found=(DiscoveredUrl(f"{SEED}nav.html", Origin.IFRAME),),
        )

        assert list(frontier) == [QueuedUrl(f"{SEED}nav.html", Origin.IFRAME)]

    def test_urls_outside_the_scope_are_not_queued(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        pages = {
            SEED: (
                "https://docs.a.org/",
                "https://docs.a.org/guide-old/",
                "https://www.a.org/guide/",
                f"{SEED}in.html",
            )
        }

        assert _urls(_crawl(frontier, pages)) == [SEED, f"{SEED}in.html"]

    def test_the_scope_is_around_the_seeds_final_url(self):
        frontier = CrawlFrontier("https://a.org/", Crawl(), sitemaps=_no_sitemaps)
        pages = {
            "https://a.org/": ("https://a.org/en/latest/x/", "https://a.org/en/other/")
        }

        visited = _crawl(
            frontier, pages, final={"https://a.org/": "https://a.org/en/latest/"}
        )

        assert _urls(visited) == ["https://a.org/", "https://a.org/en/latest/x/"]
        assert frontier.scope == CrawlScope("a.org", "/en/latest/")

    def test_a_seed_without_a_response_scopes_around_its_own_url(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        seed = next(iter(frontier))

        frontier.visited(replace(_record(seed), final_url=None), fetched=True)

        assert frontier.scope == CrawlScope("docs.a.org", "/guide/")

    def test_a_prefix_replaces_the_scope(self):
        frontier = CrawlFrontier(
            SEED, Crawl(prefix="https://docs.a.org/api"), sitemaps=_no_sitemaps
        )
        pages = {SEED: ("https://docs.a.org/api/x.html", f"{SEED}y.html")}

        visited = _crawl(frontier, pages)

        assert _urls(visited) == [SEED, "https://docs.a.org/api/x.html"]
        assert frontier.scope == CrawlScope("docs.a.org", "/api/")

    def test_variants_of_one_url_are_queued_once(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        pages = {
            SEED: (
                f"{SEED}a.html#one",
                f"{SEED}a.html#two",
                "https://DOCS.a.org:443/guide/a.html",
                f"{SEED}caf%c3%a9.html",
                f"{SEED}caf%C3%A9.html",
                SEED,
            )
        }

        assert _urls(_crawl(frontier, pages)) == [
            SEED,
            f"{SEED}a.html",
            f"{SEED}caf%C3%A9.html",
        ]

    def test_queries_and_trailing_slashes_name_other_pages(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        pages = {SEED: (f"{SEED}a", f"{SEED}a/", f"{SEED}a?v=2", f"{SEED}a?v=3")}

        assert _urls(_crawl(frontier, pages)) == [
            SEED,
            f"{SEED}a",
            f"{SEED}a/",
            f"{SEED}a?v=2",
            f"{SEED}a?v=3",
        ]

    def test_under_an_https_seed_http_links_on_its_host_are_fetched_over_https(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        pages = {SEED: ("http://docs.a.org/guide/a.html", f"{SEED}a.html")}

        assert _urls(_crawl(frontier, pages)) == [SEED, f"{SEED}a.html"]

    def test_under_an_http_seed_https_links_are_the_same_pages(self):
        seed = "http://docs.a.org/guide/"
        frontier = CrawlFrontier(seed, Crawl(), sitemaps=_no_sitemaps)
        pages = {seed: ("https://docs.a.org/guide/a.html", f"{seed}a.html")}

        assert _urls(_crawl(frontier, pages)) == [
            seed,
            "https://docs.a.org/guide/a.html",
        ]

    def test_a_final_url_already_seen_is_not_queued(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        pages = {SEED: (f"{SEED}old.html",), f"{SEED}old.html": (f"{SEED}new.html",)}

        visited = _crawl(frontier, pages, final={f"{SEED}old.html": f"{SEED}new.html"})

        assert _urls(visited) == [SEED, f"{SEED}old.html"]

    def test_invalid_urls_are_not_queued(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        pages = {SEED: (f"{SEED}a\x00b", f"{SEED}{'a' * 70_000}")}

        assert _urls(_crawl(frontier, pages)) == [SEED]

    def test_unparsable_urls_are_not_queued(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)

        assert _urls(_crawl(frontier, {SEED: ("https://[docs.a.org/guide/x",)})) == [
            SEED
        ]


class TestSitemaps:
    def test_their_pages_in_scope_are_queued_after_the_seeds_discoveries(self):
        asked = []

        def sitemaps(root: str, scope: CrawlScope) -> tuple[str, ...]:
            asked.append((root, scope))
            return (f"{SEED}b.html", "https://docs.a.org/blog/", f"{SEED}a.html")

        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=sitemaps)

        visited = _crawl(frontier, {SEED: (f"{SEED}a.html",)})

        assert [(queued.url, queued.origin) for queued in visited] == [
            (SEED, Origin.REQUESTED),
            (f"{SEED}a.html", Origin.LINK),
            (f"{SEED}b.html", Origin.SITEMAP),
        ]
        assert asked == [("https://docs.a.org/", CrawlScope("docs.a.org", "/guide/"))]

    def test_they_are_on_the_host_of_the_seeds_final_url_and_its_scheme(self):
        asked = []

        def sitemaps(root: str, scope: CrawlScope) -> tuple[str, ...]:  # noqa: ARG001
            asked.append(root)
            return ()

        frontier = CrawlFrontier("http://a.org/", Crawl(), sitemaps=sitemaps)

        _crawl(frontier, {}, final={"http://a.org/": "http://docs.a.org/guide/"})

        assert asked == ["http://docs.a.org/"]


class TestDuplicates:
    def test_a_discovered_url_ending_where_a_harvested_page_did_is_a_duplicate(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        seed = next(iter(frontier))
        frontier.visited(
            _record(seed), fetched=True, found=(_link(f"{SEED}index.html"),)
        )
        link = next(iter(frontier))

        assert frontier.duplicate_of(link, "https://docs.a.org/guide/#x") == Diagnostic(
            Code.DUPLICATE, f"same final URL as {SEED}"
        )

    def test_a_page_that_was_not_harvested_leaves_no_duplicate(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        seed = next(iter(frontier))
        frontier.visited(
            _record(seed, outcome=Outcome.FAILED),
            fetched=True,
            found=(_link(f"{SEED}index.html"),),
        )
        link = next(iter(frontier))

        assert frontier.duplicate_of(link, SEED) is None

    def test_a_requested_url_is_never_a_duplicate(self):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)
        seed = next(iter(frontier))

        assert frontier.duplicate_of(seed, SEED) is None


class TestMaxPages:
    def test_the_rest_of_the_queue_is_skipped_at_the_cap(self):
        frontier = CrawlFrontier(SEED, Crawl(max_pages=2), sitemaps=_no_sitemaps)
        pages = {SEED: (f"{SEED}a/", f"{SEED}b/", f"{SEED}c/")}

        visited = _crawl(frontier, pages)

        assert _urls(visited) == [SEED, f"{SEED}a/"]
        assert [(queued.url, queued.skip) for queued in visited[2:]] == [
            (url, Diagnostic(Code.MAX_PAGES_REACHED, "2 pages fetched (--max-pages 2)"))
            for url in (f"{SEED}b/", f"{SEED}c/")
        ]

    def test_pages_that_were_not_fetched_do_not_count(self):
        frontier = CrawlFrontier(SEED, Crawl(max_pages=2), sitemaps=_no_sitemaps)
        seed = next(iter(frontier))
        frontier.visited(
            _record(seed), fetched=True, found=(_link(f"{SEED}a/"), _link(f"{SEED}b/"))
        )
        disallowed = next(iter(frontier))
        frontier.visited(_record(disallowed, outcome=Outcome.SKIPPED), fetched=False)

        assert next(iter(frontier)) == QueuedUrl(f"{SEED}b/", Origin.LINK)


class TestByExtension:
    @pytest.mark.parametrize(
        "path",
        [
            "logo.png",
            "icon.svg",
            "font.woff2",
            "site.css",
            "app.js",
            "app.mjs",
            "mod.wasm",
        ],
    )
    def test_page_resources_are_neither_fetched_nor_recorded(self, path):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)

        assert _crawl(frontier, {SEED: (f"{SEED}{path}",)})[1:] == []

    @pytest.mark.parametrize(
        ("path", "media_type"),
        [
            ("manual.pdf", "application/pdf"),
            ("tool.zip", "application/zip"),
            ("data.json", "application/json"),
            ("intro.mp4", "video/mp4"),
            ("manual.pdf?download=1", "application/pdf"),
        ],
    )
    def test_documents_are_recorded_unfetched(self, path, media_type):
        frontier = CrawlFrontier(SEED, Crawl(max_pages=1), sitemaps=_no_sitemaps)

        visited = _crawl(frontier, {SEED: (f"{SEED}{path}",)})

        assert visited[1:] == [
            QueuedUrl(
                f"{SEED}{path}",
                Origin.LINK,
                Diagnostic(
                    Code.UNSUPPORTED_CONTENT_TYPE,
                    f"{media_type} by its extension, not fetched",
                ),
            )
        ]

    @pytest.mark.parametrize(
        "path",
        [
            "page",
            "page.html",
            "page.xhtml",
            "notes.txt",
            "notes.md",
            "page.php",
            "page.aspx",
        ],
    )
    def test_pages_are_fetched(self, path):
        frontier = CrawlFrontier(SEED, Crawl(), sitemaps=_no_sitemaps)

        assert _urls(_crawl(frontier, {SEED: (f"{SEED}{path}",)})) == [
            SEED,
            f"{SEED}{path}",
        ]
