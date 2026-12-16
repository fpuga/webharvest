import dataclasses
import json
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml

from tests.fakes import FakeFetcher
from tests.helpers import challenge_response, html_response, http_response
from webharvest import harvest as harvest_module
from webharvest.diagnostics import Code
from webharvest.extract import DEFAULT_EXTRACTOR
from webharvest.harvest import (
    HarvestReport,
    HarvestRequest,
    InvalidRequestError,
    harvest,
)
from webharvest.manifest import Outcome
from webharvest.output import OutputDirError


pytestmark = pytest.mark.integration

ROOT = "https://example.com/"
URL = "https://example.com/docs/intro"
FILE = "example.com-docs-intro.md"
PAGE = (
    "<html><body><nav>Menu</nav><main><h1>Intro</h1><p>Hello.</p></main></body></html>"
)
WEBHARVEST = version("webharvest")


def run(fetcher: FakeFetcher, out_dir: Path, *urls: str) -> HarvestReport:
    return harvest(
        HarvestRequest(urls=urls or (URL,), out_dir=out_dir),
        fetcher=fetcher,
        renderer=None,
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


class TestSeveralUrls:
    def test_each_url_gets_a_record_in_the_order_requested(
        self, fake_fetcher, tmp_path
    ):
        urls = [f"https://example.com/{name}" for name in ("b", "a", "c")]
        fake_fetcher.site(ROOT, {"/b": PAGE, "/a": PAGE})
        fake_fetcher.fail(urls[2], Code.CONNECTION_ERROR)

        report = run(fake_fetcher, tmp_path, *urls)

        assert [record["url"] for record in pages(tmp_path)] == urls
        assert [record.outcome for record in report.records] == [
            Outcome.HARVESTED,
            Outcome.HARVESTED,
            Outcome.FAILED,
        ]

    def test_a_url_requested_twice_is_fetched_once(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        run(fake_fetcher, tmp_path, URL, URL)

        assert fake_fetcher.calls == [URL]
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

    def test_the_report_holds_the_manifests_records(self, fake_fetcher, tmp_path):
        fake_fetcher.site(ROOT, {"/docs/intro": PAGE})

        report = run(fake_fetcher, tmp_path)

        assert report.manifest == tmp_path / "manifest.json"
        [record] = report.records
        assert (record.url, record.file, record.http_status) == (URL, FILE, 200)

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


class TestRequest:
    @pytest.mark.parametrize(
        ("url", "problem"),
        [
            ("ftp://example.com/file", "not an http or https URL"),
            ("example.com/page", "not an http or https URL"),
            ("http://", "no host"),
            ("https:///path", "no host"),
            ("http://[::1/", "Invalid port"),
            ("http://example.com:99999/", "port 99999 out of range"),
            ("http://example.com:abc/", "Invalid port"),
            ("http://exa\tmple.com/", "non-printable"),
            ("http://example.com/\n", "non-printable"),
            # httpx's IDNA check raises idna's own error, not httpx.InvalidURL.
            ("http://xn--/", "Malformed A-label"),
        ],
    )
    def test_a_url_that_cannot_be_fetched_is_refused(self, tmp_path, url, problem):
        with pytest.raises(InvalidRequestError, match=problem) as error:
            HarvestRequest(urls=(URL, url), out_dir=tmp_path)

        assert repr(url) in str(error.value)

    def test_a_request_needs_a_url(self, tmp_path):
        with pytest.raises(InvalidRequestError, match="no URL"):
            HarvestRequest(urls=(), out_dir=tmp_path)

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
