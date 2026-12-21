import json
from pathlib import Path

import pytest

from bench.corpus import Case
from bench.replay import SnapshotFetcher
from webharvest.diagnostics import Code
from webharvest.fetch import FetchError


pytestmark = pytest.mark.integration

SEED = "https://docs.example.com/"
FINAL = "https://docs.example.com/en/latest/"
SITEMAP = "https://docs.example.com/sitemap.xml"


def corpus(root: Path) -> list[Case]:
    """Two cases: a redirected seed with a captured sitemap, and a DNS failure."""
    seed = root / "seed"
    seed.mkdir(parents=True)
    meta = {
        "page": {
            "requested_url": SEED,
            "final_url": FINAL,
            "status": 200,
            "headers": {"content-type": "text/html"},
            "file": "page.html",
        },
        "extra": [
            {
                "requested_url": SITEMAP,
                "final_url": SITEMAP,
                "status": 200,
                "headers": {"content-type": "text/xml"},
                "file": "extra-1.html",
            }
        ],
    }
    (seed / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (seed / "page.html").write_bytes(b"<p>Docs</p>")
    (seed / "extra-1.html").write_bytes(b"<urlset/>")
    dns = root / "dns"
    dns.mkdir()
    meta = {
        "page": {
            "requested_url": "https://gone.example",
            "error_kind": "dns_error",
            "error": "Name or service not known",
        }
    }
    (dns / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return [
        Case("seed", SEED, "discovery", "reproducible", (), {}),
        Case("dns", "https://gone.example", "diagnostic", "reproducible", (), {}),
    ]


class TestSnapshotFetcher:
    def test_a_captured_url_is_answered_as_captured(self, tmp_path):
        fetcher = SnapshotFetcher(corpus(tmp_path), tmp_path)

        response = fetcher.fetch(SEED)

        assert (response.url, response.final_url, response.status) == (SEED, FINAL, 200)
        assert response.headers == {"content-type": "text/html"}
        assert response.body == b"<p>Docs</p>"

    def test_a_captured_final_url_is_answered_too(self, tmp_path):
        fetcher = SnapshotFetcher(corpus(tmp_path), tmp_path)

        assert fetcher.fetch(FINAL).body == b"<p>Docs</p>"

    def test_an_extra_url_of_any_case_is_answered(self, tmp_path):
        fetcher = SnapshotFetcher(corpus(tmp_path), tmp_path)

        assert fetcher.fetch(SITEMAP).body == b"<urlset/>"

    def test_urls_are_looked_up_normalised(self, tmp_path):
        fetcher = SnapshotFetcher(corpus(tmp_path), tmp_path)

        assert fetcher.fetch("HTTPS://Docs.Example.com:443/#top").final_url == FINAL

    def test_a_captured_failure_raises_its_diagnostic(self, tmp_path):
        fetcher = SnapshotFetcher(corpus(tmp_path), tmp_path)

        with pytest.raises(FetchError) as raised:
            fetcher.fetch("https://gone.example")

        assert raised.value.diagnostic.code == Code.DNS_ERROR

    @pytest.mark.parametrize(
        "url",
        [
            "https://docs.example.com/robots.txt",
            "https://docs.example.com/a/sitemap.xml",
        ],
    )
    def test_an_uncaptured_robots_txt_or_sitemap_is_not_found(self, tmp_path, url):
        fetcher = SnapshotFetcher(corpus(tmp_path), tmp_path)

        response = fetcher.fetch(url)

        assert (response.status, response.body) == (404, b"")

    def test_an_uncaptured_page_is_a_placeholder_text_page(self, tmp_path):
        fetcher = SnapshotFetcher(corpus(tmp_path), tmp_path)
        url = "https://docs.example.com/en/latest/faq/"

        response = fetcher.fetch(url)

        assert (response.final_url, response.status) == (url, 200)
        assert response.media_type == "text/plain"
        assert url.encode() in response.body
