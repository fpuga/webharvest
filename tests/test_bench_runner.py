import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from bench.corpus import Case
from bench.model import Extraction, Page
from bench.prepass import prepass
from bench.runner import Config, StaleCacheError, rescore_live, run_one


pytestmark = pytest.mark.integration

PAGE_URL = "https://example.com/challenge"


@dataclass
class EchoExtractor:
    """Returns the HTML it was given as the Markdown body, and records it."""

    name: str = "echo"
    family: str = "full-page"
    command: str = "echo"
    seen: list[Page] = field(default_factory=list)

    def version(self) -> str:
        return "1"

    def extract(self, page: Page) -> Extraction:
        self.seen.append(page)
        return Extraction(markdown=page.html)


def snapshot(root: Path, case_id: str, html: str) -> None:
    directory = root / case_id
    directory.mkdir(parents=True)
    page = {"final_url": PAGE_URL, "status": 202, "headers": {}}
    (directory / "meta.json").write_text(json.dumps({"page": page}), encoding="utf-8")
    (directory / "page.html").write_text(html, encoding="utf-8")


def case(case_id: str, expect: dict) -> Case:
    return Case(case_id, PAGE_URL, "diagnostic", "reproducible", (), expect)


class TestEmptySnapshot:
    def test_empty_body_is_scored_with_the_pre_pass(self, tmp_path):
        # An AWS WAF 202 challenge may have an empty body.
        snapshot(tmp_path / "snapshots", "waf", "")
        extractor = EchoExtractor()
        config = Config(extractor, prepass=prepass)

        outcome = run_one(
            config,
            case("waf", {"no_content_from": ["Verifying"]}),
            output_dir=tmp_path / "output",
            snapshots=tmp_path / "snapshots",
        )

        assert (outcome.status, outcome.output_chars) == ("ok", 0)
        assert [a["outcome"] for a in outcome.assertions] == ["pass"]
        assert extractor.seen[0].html == ""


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
