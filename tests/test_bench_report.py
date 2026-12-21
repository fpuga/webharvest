import pytest

from bench.corpus import Case
from bench.report import p90, render


pytestmark = pytest.mark.unit


class TestP90:
    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            ([5.0], 5.0),
            ([float(n) for n in range(1, 11)], 9.0),
            ([float(n) for n in range(1, 21)], 18.0),
            ([float(n) for n in range(1, 40)], 36.0),
        ],
    )
    def test_nearest_rank(self, seconds, expected):
        # Nearest rank: the ceil(0.9 * n)-th smallest value.
        assert p90(list(reversed(seconds))) == expected


CASE = Case("blog", "https://example.com/blog", "extraction", "reproducible", (), {})
CONFIG = "tool@static"
BASELINE = "harvest_web@static"


def assertion(key: str, target: str, outcome: str) -> dict:
    return {"key": key, "target": target, "outcome": outcome, "detail": ""}


def results(
    assertions: list[dict],
    config_id: str = CONFIG,
    *,
    prepass: bool = False,
    input_kind: str = "static",
) -> dict:
    config = {
        "id": config_id,
        "extractor": "tool",
        "family": "full-page",
        "version": "1",
        "prepass": prepass,
        "input": input_kind,
        "command": "tool",
    }
    result = {"case": CASE.id, "config": config_id, "status": "ok", "reason": None}
    return {
        "corpus": {"manifest_sha256": "0" * 64, "snapshots": {}},
        "configs": [config],
        "results": [{**result, "assertions": assertions}],
    }


def combined(*documents: dict) -> dict:
    """One results document with the configs and results of every ``documents``."""
    return {
        "corpus": documents[0]["corpus"],
        "configs": [c for d in documents for c in d["configs"]],
        "results": [r for d in documents for r in d["results"]],
    }


def section(markdown: str, heading: str) -> list[str]:
    """The table rows of one ``## heading`` section."""
    lines = markdown.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return [line for line in lines.splitlines() if line.startswith("| ")]


class TestCeiling:
    def test_compares_body_assertions_only_on_both_sides(self):
        # Regression: the ceiling counted Jina's metadata while the text compared body-only.
        local = results(
            [
                assertion("contains", "a", "pass"),
                assertion("metadata", "author", "pass"),
            ]
        )
        ceiling_assertions = [
            assertion("contains", "a", "pass"),
            assertion("metadata", "date_published", "fail"),
        ]
        ceilings = {
            "service": "jina-reader",
            "fetched_on": "2026-12-11",
            "results": [
                {"case": CASE.id, "reason": None, "assertions": ceiling_assertions}
            ],
        }

        rows = section(
            render(local, None, ceilings, [CASE]), "Ceiling (live, not verified)"
        )

        assert rows[1] == "| `blog` | 1/1 |  | 1/1 |"
        assert rows[2] == "| **Total** | 1/1 |  | 1/1 |"

    def test_says_when_the_cached_body_was_re_scored(self):
        ceilings = {
            "service": "jina-reader",
            "fetched_on": "2026-12-11",
            "rescored_on": "2026-12-12",
            "results": [],
        }

        markdown = render(results([]), None, ceilings, [CASE])

        assert "Re-scored from the cached body on 2026-12-12" in markdown


class TestMetadataByField:
    def test_scores_each_field_apart(self):
        # Regression: the `metadata-date-modified` pattern bucket was read as a date_modified score.
        document = results(
            [
                assertion("contains", "a", "fail"),
                assertion("metadata", "author", "pass"),
                assertion("metadata", "date_published", "n/a"),
                assertion("metadata", "date_modified", "fail"),
            ]
        )

        rows = section(render(document, None, None, [CASE]), "Metadata by field")

        assert rows[0] == (
            "| Config | title | author | date_published | date_modified |"
        )
        assert rows[1] == f"| `{CONFIG}` | — | 1/1 | — | 0/1 |"

    def test_leaves_out_configs_without_metadata(self):
        document = results(
            [assertion("contains", "a", "pass"), assertion("metadata", "author", "n/a")]
        )

        assert "## Metadata by field" not in render(document, None, None, [CASE])


class TestScorerValidation:
    def verdict(self, assertions: list[dict]) -> str:
        markdown = render(results(assertions, BASELINE), None, None, [CASE])
        return section(markdown, "Scorer validation")[1].split(" | ")[-1].rstrip(" |")

    def test_a_reproducible_failure_in_a_field_it_cannot_produce_is_consistent(self):
        # Regression: harvest_web's missing date_modified is n/a.
        assertions = [
            assertion("contains", "a", "pass"),
            assertion("metadata", "date_modified", "n/a"),
        ]

        assert (
            self.verdict(assertions)
            == "consistent: cannot produce metadata: date_modified"
        )

    def test_a_reproducible_case_without_a_failure_is_a_mismatch(self):
        assertions = [
            assertion("contains", "a", "pass"),
            assertion("diagnostic", "http_error", "n/a"),
        ]

        assert self.verdict(assertions) == "**MISMATCH**: no failure"


# The pre-pass changes the HTML that an extractor also reads its metadata from, so a
# metadata gain would pass for a body gain.
BODY_PASSES = assertion("contains", "a", "pass")
WITHOUT_METADATA = [BODY_PASSES, assertion("metadata", "author", "fail")]
WITH_METADATA = [BODY_PASSES, assertion("metadata", "author", "pass")]


class TestPrepassEffect:
    def test_counts_body_assertions_only(self):
        # Regression: defuddle's +4 was +3 on the body and +1 date_published.
        document = combined(
            results(WITHOUT_METADATA),
            results(WITH_METADATA, "tool+pp@static", prepass=True),
        )

        rows = section(render(document, None, None, [CASE]), "Pre-pass effect")

        assert rows[1] == f"| `{CONFIG}` | 1/1 (100 %) | 1/1 (100 %) | +0 |"


class TestHeadlessInput:
    def test_counts_body_assertions_only(self):
        document = combined(
            results(WITHOUT_METADATA),
            results(WITH_METADATA, "tool@rendered", input_kind="rendered"),
        )

        rows = section(render(document, None, None, [CASE]), "Headless input")

        assert rows[1] == "| `tool@rendered` | 1 | 1/1 | 1/1 |"


def reporting(document: dict, *reported: str) -> dict:
    """``document`` with its one result recording ``reported`` as its ``pipeline_diagnostics``."""
    [result] = document["results"]
    return {**document, "results": [{**result, "pipeline_diagnostics": list(reported)}]}


class TestLossDetector:
    def test_lists_what_each_case_reported(self):
        document = reporting(
            results([BODY_PASSES]), "suspected_loss: li 3→0", "no_content: none"
        )

        rows = section(render(document, None, None, [CASE]), "Loss detector")

        assert rows[0] == "| Config | Case | Reported |"
        assert rows[1] == (
            f"| C1 `{CONFIG}` | `blog` | suspected_loss: li 3→0; no_content: none |"
        )

    def test_a_config_that_reported_nothing_says_so(self):
        document = reporting(results([BODY_PASSES]))

        rows = section(render(document, None, None, [CASE]), "Loss detector")

        assert rows[1] == f"| C1 `{CONFIG}` | — | nothing |"

    def test_leaves_out_configs_that_cannot_report(self):
        markdown = render(results([BODY_PASSES]), None, None, [CASE])

        assert "## Loss detector" not in markdown
