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


def results(assertions: list[dict], config_id: str = CONFIG) -> dict:
    config = {
        "id": config_id,
        "extractor": "tool",
        "family": "full-page",
        "version": "1",
        "prepass": False,
        "input": "static",
        "command": "tool",
    }
    result = {"case": CASE.id, "config": config_id, "status": "ok", "reason": None}
    return {
        "corpus": {"manifest_sha256": "0" * 64, "snapshots": {}},
        "configs": [config],
        "results": [{**result, "assertions": assertions}],
    }


def section(markdown: str, heading: str) -> list[str]:
    """The table rows of one ``## heading`` section."""
    lines = markdown.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return [line for line in lines.splitlines() if line.startswith("| ")]


class TestCeiling:
    def test_compares_body_assertions_only_on_both_sides(self):
        # Ticket 15: the ceiling counted Jina's metadata while the text compared body-only.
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
        # Ticket 15: the `metadata-date-modified` pattern bucket was read as a date_modified score.
        document = results(
            [
                assertion("contains", "a", "fail"),
                assertion("metadata", "author", "pass"),
                assertion("metadata", "date_published", "n/a"),
                assertion("metadata", "date_modified", "fail"),
            ]
        )

        rows = section(render(document, None, None, [CASE]), "Metadata by field")

        assert rows[0] == "| Config | author | date_published | date_modified |"
        assert rows[1] == f"| `{CONFIG}` | 1/1 | — | 0/1 |"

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
        # Ticket 15: after ticket 13, harvest_web's missing date_modified is n/a.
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
            assertion("diagnostic", "http_404", "n/a"),
        ]

        assert self.verdict(assertions) == "**MISMATCH**: no failure"
