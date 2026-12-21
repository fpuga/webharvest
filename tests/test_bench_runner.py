import hashlib
import json
import multiprocessing
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import pytest
from lxml import html as lxml_html

from bench.corpus import REPLAY, Case
from bench.model import Extraction, Page
from bench.runner import Config, StaleCacheError, rescore_live, run, run_one
from tests.fakes import EchoSubject


pytestmark = pytest.mark.integration

PAGE_URL = "https://example.com/challenge"


def snapshot(root: Path, case_id: str, html: str, **headers: str) -> None:
    directory = root / case_id
    directory.mkdir(parents=True)
    page = {"final_url": PAGE_URL, "status": 202, "headers": headers}
    (directory / "meta.json").write_text(json.dumps({"page": page}), encoding="utf-8")
    (directory / "page.html").write_text(html, encoding="utf-8")


def case(case_id: str, expect: dict) -> Case:
    return Case(case_id, PAGE_URL, "diagnostic", "reproducible", (), expect)


class TestEmptySnapshot:
    def test_empty_body_is_scored_with_the_pre_pass(
        self, tmp_path, echo_subject: EchoSubject
    ):
        # An AWS WAF 202 challenge may have an empty body.
        snapshot(tmp_path / "snapshots", "waf", "")
        config = Config(echo_subject, prepass=True)

        outcome = run_one(
            config,
            case("waf", {"no_content_from": ["Verifying"]}),
            output_dir=tmp_path / "output",
            snapshots=tmp_path / "snapshots",
        )

        assert outcome.status == "ok"
        assert [a["outcome"] for a in outcome.assertions] == ["pass"]
        # The pre-pass parses it as webharvest does: an empty document.
        assert echo_subject.calls[0].html == "<html><body></body></html>"


class TestTextPage:
    def run(self, tmp_path: Path, subject, content_type: str):
        snapshot(
            tmp_path / "snapshots",
            "notes",
            "# Notes\n",
            **{"content-type": content_type},
        )
        return run_one(
            Config(subject, prepass=False),
            case("notes", {"contains": ["Notes"], "metadata": {"title": "Notes"}}),
            output_dir=tmp_path / "output",
            snapshots=tmp_path / "snapshots",
        )

    def test_is_not_applicable_to_a_subject_that_extracts_html(
        self, tmp_path, echo_subject: EchoSubject
    ):
        outcome = self.run(tmp_path, echo_subject, "text/markdown; charset=utf-8")

        assert (outcome.status, outcome.reason) == (
            "skipped",
            "text page (text/markdown): only webharvest@replay harvests it",
        )
        assert [a["outcome"] for a in outcome.assertions] == ["n/a", "n/a"]
        assert echo_subject.calls == []

    def test_an_html_page_is_extracted(self, tmp_path, echo_subject: EchoSubject):
        outcome = self.run(tmp_path, echo_subject, "text/html; charset=utf-8")

        assert outcome.status == "ok"
        assert len(echo_subject.calls) == 1


@dataclass(frozen=True)
class ReportingSubject:
    """A subject that reports what webharvest's pipeline would: ``pipeline_diagnostics``."""

    pipeline_diagnostics: tuple[str, ...]
    name: str = "reporting"
    family: str = "boundary+converter"
    command: str = "reporting"

    def version(self) -> str:
        return "1"

    def extract(self, page: Page) -> Extraction:
        return Extraction(
            markdown=page.html, pipeline_diagnostics=self.pipeline_diagnostics
        )


class TestReported:
    def outcome(self, tmp_path: Path, subject) -> dict:
        snapshot(tmp_path / "snapshots", "page", "<p>Text</p>")
        return run_one(
            Config(subject, prepass=False),
            case("page", {}),
            output_dir=tmp_path / "output",
            snapshots=tmp_path / "snapshots",
        ).record()

    def test_what_the_pipeline_reported_is_recorded(self, tmp_path):
        subject = ReportingSubject(("suspected_loss: li 3→0",))

        assert self.outcome(tmp_path, subject)["pipeline_diagnostics"] == [
            "suspected_loss: li 3→0"
        ]

    def test_a_subject_that_reports_nothing_has_no_record_of_it(
        self, tmp_path, echo_subject: EchoSubject
    ):
        assert "pipeline_diagnostics" not in self.outcome(tmp_path, echo_subject)


@dataclass(frozen=True)
class CaseEcho:
    """A ``HarvestSubject`` whose Markdown body is the id of the case it was given."""

    name: str = "case-echo"
    family: str = "harvest"
    command: str = "case-echo"

    def version(self) -> str:
        return "1"

    def harvest(self, case: Case) -> Extraction:
        return Extraction(markdown=case.id, diagnostics=())


class TestHarvestSubject:
    def run(self, tmp_path: Path, the_case: Case):
        snapshot(tmp_path / "snapshots", the_case.id, "")
        return run_one(
            Config(CaseEcho(), prepass=False, input=REPLAY),
            the_case,
            output_dir=tmp_path / "output",
            snapshots=tmp_path / "snapshots",
        )

    def test_is_given_the_case_and_scored_against_its_url(self, tmp_path):
        outcome = self.run(tmp_path, case("waf", {"diagnostic": "challenge"}))

        assert outcome.config == "case-echo@replay"
        assert (
            tmp_path / "output" / "case-echo@replay" / "waf.md"
        ).read_text() == "waf"
        assert [a["outcome"] for a in outcome.assertions] == ["fail"]

    @pytest.mark.parametrize(
        ("prepass", "input_kind"), [(True, REPLAY), (False, "static")]
    )
    def test_runs_only_on_the_replay_without_a_pre_pass(self, prepass, input_kind):
        with pytest.raises(ValueError, match="HarvestSubject"):
            Config(CaseEcho(), prepass=prepass, input=input_kind)

    def test_only_a_harvest_subject_reads_the_replay(self, echo_subject: EchoSubject):
        with pytest.raises(ValueError, match="HarvestSubject"):
            Config(echo_subject, prepass=False, input=REPLAY)

    def test_skips_a_live_only_case(self, tmp_path):
        live = replace(case("tree", {}), live_only=True)

        outcome = self.run(tmp_path, live)

        assert (outcome.status, outcome.reason) == (
            "skipped",
            "live only: the snapshots cannot answer this case",
        )


def ceiling_record(case_id: str, markdown: str, assertions: list[dict]) -> dict:
    return {
        "case": case_id,
        "config": "jina-reader@live",
        "status": "ok",
        "reason": None,
        "output_sha256": hashlib.sha256(markdown.encode()).hexdigest(),
        "output_chars": len(markdown),
        "assertions": assertions,
    }


CEILING_EXPECT = {"contains": ["Plans"], "metadata": {"date_published": "2026-01-02"}}


class TestRescoreLive:
    def cache(self, root: Path, case_id: str, markdown: str) -> Path:
        directory = root / "jina-reader@live"
        directory.mkdir(parents=True)
        (directory / f"{case_id}.md").write_text(markdown, encoding="utf-8")
        return root

    def test_scores_the_cached_body_with_the_current_rules(self, tmp_path):
        output_dir = self.cache(tmp_path, "blog", "Plans")
        stale = [
            {"key": "contains", "target": "Plans", "outcome": "fail", "detail": ""}
        ]
        record = ceiling_record("blog", "Plans", stale)

        [outcome] = rescore_live(
            "jina-reader", [record], [case("blog", CEILING_EXPECT)], output_dir
        )

        # The cache keeps the body only: Jina's metadata is lost, so it is n/a.
        assert [(a["key"], a["outcome"]) for a in outcome.assertions] == [
            ("contains", "pass"),
            ("metadata", "n/a"),
        ]
        assert outcome.record() == {**record, "assertions": outcome.assertions}

    def test_refuses_a_cache_that_is_not_the_scored_output(self, tmp_path):
        output_dir = self.cache(tmp_path, "blog", "Plans, edited")
        record = ceiling_record("blog", "Plans", [])

        with pytest.raises(StaleCacheError, match="blog"):
            rescore_live(
                "jina-reader", [record], [case("blog", CEILING_EXPECT)], output_dir
            )


SHARED_PARSER = lxml_html.HTMLParser(encoding="utf-8")
"""Module-level, like readability-lxml's and trafilatura's parsers."""


@dataclass
class SharedParserSubject:
    """Parses first with a parser every thread shares, then interns many unique names."""

    name: str = "shared-parser"
    family: str = "full-page"
    command: str = "shared-parser"

    def version(self) -> str:
        return "1"

    def extract(self, page: Page) -> Extraction:
        lxml_html.document_fromstring(page.html.encode(), parser=SHARED_PARSER)
        own = lxml_html.HTMLParser(encoding="utf-8")
        for i in range(300):
            tags = "".join(
                f"<x{page.case_id}a{i}b{j} data-{page.case_id}-{i}-{j}='v'>t</x{page.case_id}a{i}b{j}>"
                for j in range(30)
            )
            lxml_html.document_fromstring(f"<div>{tags}</div>".encode(), parser=own)
        return Extraction(markdown="")


def run_shared_parser_pool(root: Path) -> None:
    """Run in a fresh process: the pool's threads have never used lxml."""
    lxml_html.document_fromstring(b"<p>main</p>", parser=SHARED_PARSER)
    ids = [f"c{n}" for n in range(8)]
    for case_id in ids:
        snapshot(root / "snapshots", case_id, "<p>page</p>")
    run(
        [Config(SharedParserSubject(), prepass=False)],
        [case(case_id, {}) for case_id in ids],
        jobs=8,
        run_task=partial(
            run_one, output_dir=root / "output", snapshots=root / "snapshots"
        ),
    )


class TestThreadPool:
    def test_threads_whose_first_parser_is_shared_do_not_crash(self, tmp_path):
        # A thread adopts the libxml2 dictionary of the first parser it
        # uses; with a shared parser that is another thread's, and the threads then
        # corrupt it. A native abort kills the process, hence the child process.
        child = multiprocessing.get_context("spawn").Process(
            target=run_shared_parser_pool, args=(tmp_path,)
        )
        child.start()
        child.join(timeout=60)
        if child.is_alive():
            child.kill()
        assert child.exitcode == 0
