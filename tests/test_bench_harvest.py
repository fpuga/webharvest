import json
from pathlib import Path

import pytest

from bench.corpus import Case
from bench.extractors.harvest import WebharvestSubject, read_output
from webharvest.output import manifest_path


pytestmark = pytest.mark.integration

SEED = "https://docs.example.com/guide/"
PROSE = "Words that make the main content long enough to need no render. " * 5
PAGE = f"""<!DOCTYPE html>
<html lang="en"><head><title>Guide</title>
<meta name="author" content="Ada Lovelace">
<meta property="article:published_time" content="2026-01-02">
</head><body><main><h1>Guide</h1><p>{PROSE}</p>
<a href="install/">Install</a> <a href="usage/">Usage</a> <a href="/blog/">Blog</a>
<a href="logo.png">Logo</a></main></body></html>"""


def capture(root: Path, case_id: str, page: dict, body: bytes | None) -> None:
    directory = root / case_id
    directory.mkdir(parents=True)
    if body is not None:
        (directory / "page.html").write_bytes(body)
        page = {**page, "file": "page.html"}
    (directory / "meta.json").write_text(json.dumps({"page": page}), encoding="utf-8")


def html_capture(url: str, status: int = 200, **headers: str) -> dict:
    return {
        "requested_url": url,
        "final_url": url,
        "status": status,
        "headers": {"content-type": "text/html; charset=utf-8", **headers},
    }


@pytest.fixture
def corpus(tmp_path: Path) -> tuple[list[Case], Path]:
    capture(tmp_path, "guide", html_capture(SEED), PAGE.encode())
    waf = html_capture(
        "https://waf.example/", 202, **{"x-amzn-waf-action": "challenge"}
    )
    capture(tmp_path, "waf", waf, b"<p>Verifying you are human</p>")
    cases = [
        Case("guide", SEED, "extraction", "reproducible", (), {}),
        Case("waf", "https://waf.example/", "diagnostic", "changed", (), {}),
    ]
    return cases, tmp_path


def subject_for(corpus: tuple[list[Case], Path]) -> WebharvestSubject:
    cases, root = corpus
    return WebharvestSubject(cases, root)


class TestPage:
    def test_scores_the_body_and_the_frontmatters_metadata(self, corpus):
        extraction = subject_for(corpus).harvest(corpus[0][0])

        assert extraction.markdown.startswith("# Guide\n")
        assert "Ada Lovelace" not in extraction.markdown
        assert extraction.metadata == {
            "title": "Guide",
            "author": "Ada Lovelace",
            "date_published": "2026-01-02",
            "date_modified": "",
        }
        assert extraction.diagnostics == ()
        assert extraction.pages is None

    def test_a_failed_page_has_its_diagnostics_and_no_body(self, corpus):
        extraction = subject_for(corpus).harvest(corpus[0][1])

        assert extraction.markdown == ""
        assert extraction.metadata is None
        assert extraction.diagnostics == ("challenge",)

    def test_a_text_page_is_scored_as_passthrough_writes_it(self, tmp_path):
        url = "https://docs.example.com/notes.md"
        page = {**html_capture(url), "headers": {"content-type": "text/markdown"}}
        capture(
            tmp_path, "notes", page, b"\xef\xbb\xbf> Notice\r\n\r\n# Notes\r\nBody\r\n"
        )
        case = Case("notes", url, "text-page", "control", (), {})

        extraction = WebharvestSubject([case], tmp_path).harvest(case)

        assert extraction.markdown == "> Notice\n\n# Notes\nBody\n"
        assert extraction.metadata == {
            "title": "Notes",
            "author": "",
            "date_published": "",
            "date_modified": "",
        }

    def test_the_page_file_is_read_with_its_line_endings_as_written(self, tmp_path):
        record = {
            "url": SEED,
            "final_url": SEED,
            "outcome": "harvested",
            "file": "guide.md",
            "diagnostics": [],
        }
        manifest_path(tmp_path).write_text(
            json.dumps({"pages": [record]}), encoding="utf-8"
        )
        (tmp_path / "guide.md").write_bytes(b"---\ntitle: Guide\n---\n\nOne\r\nTwo\r")

        extraction = read_output(tmp_path, crawl=False)

        assert extraction.markdown == "One\r\nTwo\r"


class TestCrawl:
    def crawl(self, corpus, max_pages: int | None = None):
        seed = Case(
            "guide", SEED, "discovery", "reproducible", (), {}, max_pages=max_pages
        )
        return subject_for(corpus).harvest(seed)

    def test_uncaptured_pages_in_scope_are_harvested_as_placeholders(self, corpus):
        extraction = self.crawl(corpus)

        assert extraction.pages == (
            SEED,
            "https://docs.example.com/guide/install/",
            "https://docs.example.com/guide/usage/",
        )
        # Out of scope (/blog/) and page resources (logo.png) are never recorded.
        assert set(extraction.url_diagnostics or {}) == set(extraction.pages)

    def test_the_cases_max_pages_bounds_the_crawl(self, corpus):
        extraction = self.crawl(corpus, max_pages=2)

        assert len(extraction.pages or ()) == 2
        assert extraction.url_diagnostics["https://docs.example.com/guide/usage/"] == (
            "max_pages_reached",
        )
