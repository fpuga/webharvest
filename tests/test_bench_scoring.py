import pytest

from bench.model import Extraction
from bench.scoring import FAIL, NOT_APPLICABLE, PASS, plain, score


pytestmark = pytest.mark.unit

PAGE_URL = "https://example.com/docs/page.html"


def outcomes(expect: dict, extraction: Extraction) -> list[tuple[str, str, str]]:
    return [(a.key, a.target, a.outcome) for a in score(expect, extraction, PAGE_URL)]


def md(markdown: str, **kwargs) -> Extraction:
    return Extraction(markdown=markdown, **kwargs)


class TestPlainMatching:
    def test_removes_backslash_escapes_and_collapses_ascii_whitespace(self):
        assert plain("snake\\_case  \n\t<a \\<b>") == "snake_case <a <b>"

    def test_keeps_nbsp(self):
        assert plain("a\xa0 b") == "a\xa0 b"

    def test_contains_uses_plain_matching(self):
        result = outcomes(
            {"contains": ["max_pages value", "absent"]}, md("the max\\_pages\nvalue")
        )

        assert result == [
            ("contains", "max_pages value", PASS),
            ("contains", "absent", FAIL),
        ]

    def test_contains_is_case_sensitive(self):
        assert outcomes({"contains": ["Exit"]}, md("exit codes"))[0][2] == FAIL

    def test_not_contains(self):
        result = outcomes({"not_contains": ["\xa0", "nav"]}, md("a\xa0b"))

        assert [r[2] for r in result] == [FAIL, PASS]


class TestRegex:
    def test_regex_is_multiline_on_the_raw_body(self):
        result = outcomes(
            {"regex": [r"^- \[Database"], "not_regex": [r"^\| 1 2 3"]},
            md("compared:\n\n- [Database](#db)\n| 1 2 3 | code |"),
        )

        assert [r[2] for r in result] == [PASS, FAIL]


class TestImages:
    def test_matches_alt_and_resolved_src(self):
        result = outcomes(
            {
                "images": [
                    {"alt": "Setting sources", "src": "https://example.com/img/a b.png"}
                ]
            },
            md("![Setting sources](../img/a%20b.png)"),
        )

        assert result[0][2] == PASS

    def test_empty_alt_matches_any_alt(self):
        expect = {"images": [{"alt": "", "src": "https://example.com/x.png"}]}

        assert outcomes(expect, md("![whatever](/x.png)"))[0][2] == PASS

    def test_alt_must_match_when_given(self):
        expect = {"images": [{"alt": "Diagram", "src": "https://example.com/x.png"}]}

        assert outcomes(expect, md("![](/x.png)"))[0][2] == FAIL

    def test_image_inside_a_link(self):
        expect = {"images": [{"alt": "A", "src": "https://example.com/x.png?2"}]}

        assert outcomes(expect, md("[![A](/x.png?2)](/x.png)"))[0][2] == PASS

    def test_alt_text_alone_is_not_an_image(self):
        expect = {"images": [{"alt": "A", "src": "https://example.com/x.png"}]}

        assert outcomes(expect, md("A"))[0][2] == FAIL


class TestLinks:
    def test_matches_resolved_and_percent_decoded_href(self):
        expect = {"links": [{"href": "https://example.com/2011/02/18/a-%e2%80%93-b/"}]}

        assert outcomes(expect, md("[x](/2011/02/18/a-%E2%80%93-b/)"))[0][2] == PASS

    def test_in_page_anchor_resolves_against_the_page(self):
        expect = {"links": [{"href": "#scripts", "text": "Scripts Folder"}]}

        assert outcomes(expect, md("- [Scripts Folder](#scripts)"))[0][2] == PASS

    def test_text_must_match_when_given(self):
        expect = {"links": [{"href": "#scripts", "text": "Scripts Folder"}]}

        assert outcomes(expect, md("[Scripts](#scripts)"))[0][2] == FAIL

    def test_root_rewritten_anchor_does_not_match(self):
        expect = {"links": [{"href": "#scripts"}]}

        assert outcomes(expect, md("[x](https://example.com#scripts)"))[0][2] == FAIL

    def test_autolink(self):
        expect = {"links": [{"href": "https://sourceforge.net/projects/apgdiff/"}]}

        assert (
            outcomes(expect, md("<https://sourceforge.net/projects/apgdiff/>"))[0][2]
            == PASS
        )


class TestCodeBlocks:
    def test_contains_and_language(self):
        body = "```csharp\npublic class A : Migration\n```\n\n~~~\n-- Pre-execution script\n~~~\n"
        expect = {
            "code_blocks": [
                {"lang": "csharp", "contains": "public class A : Migration"},
                {"lang": "sql", "contains": "-- Pre-execution script"},
                {"contains": "-- Pre-execution script"},
            ]
        }

        assert [r[2] for r in outcomes(expect, md(body))] == [PASS, FAIL, PASS]

    def test_text_outside_a_fence_does_not_count(self):
        expect = {"code_blocks": [{"contains": "apgdiff --ignore"}]}

        assert outcomes(expect, md("run apgdiff --ignore now"))[0][2] == FAIL


class TestRows:
    TABLE = (
        "| Feature | Standard | Pro |\n"
        "| --- | --- | --- |\n"
        "| Snapshots of the schema | ✓ | ✓ |\n"
        "| Backup files | | ![Yes](/img/yes.png) |\n"
        "| Folders | ✗ | |\n"
    )

    def test_reads_cells_under_the_named_columns(self):
        expect = {
            "rows": [
                {
                    "label": "Snapshots",
                    "columns": ["Standard", "Pro"],
                    "values": ["yes", "yes"],
                },
                {
                    "label": "Backup files",
                    "columns": ["Standard", "Pro"],
                    "values": ["no", "yes"],
                },
                {
                    "label": "Folders",
                    "columns": ["Pro", "Standard"],
                    "values": ["no", "no"],
                },
            ]
        }

        assert [r[2] for r in outcomes(expect, md(self.TABLE))] == [PASS, PASS, PASS]

    def test_blank_cells_fail_a_yes(self):
        body = "| Feature | Standard | Pro |\n| --- | --- | --- |\n| Snapshots | | |\n"
        expect = {
            "rows": [
                {
                    "label": "Snapshots",
                    "columns": ["Standard", "Pro"],
                    "values": ["yes", "yes"],
                }
            ]
        }

        result = score(expect, md(body), PAGE_URL)[0]

        assert result.outcome == FAIL
        assert "Standard: got no, want yes" in result.detail

    def test_label_cell_is_the_first_cell_with_text(self):
        # Altova: two mobile-only icon cells precede the label cell.
        body = (
            "|  |  |  | Enterprise | Professional |\n"
            "|---|---|---|---|---|\n"
            "| ![](/e.gif) |  | Line charts | ![](/bullet_edition.png) |  |\n"
        )
        expect = {
            "rows": [
                {
                    "label": "Line charts",
                    "columns": ["Enterprise", "Professional"],
                    "values": ["yes", "no"],
                }
            ]
        }

        assert outcomes(expect, md(body))[0][2] == PASS

    def test_columns_named_in_a_row_below_an_empty_header(self):
        # ApexSQL: "ApexSQL | Redgate" above "Professional | Standard | Pro".
        body = (
            "|  |  |  |  |\n| --- | --- | --- | --- |\n"
            "|  | ApexSQL | Redgate | |\n"
            "|  | Professional | Standard | Pro |\n"
            "| [Create rollback script](/r) | ✓ |  |  |\n"
        )
        expect = {
            "rows": [
                {
                    "label": "Create rollback script",
                    "columns": ["Professional", "Standard", "Pro"],
                    "values": ["yes", "no", "no"],
                }
            ]
        }

        assert outcomes(expect, md(body))[0][2] == PASS

    def test_label_in_a_link_on_a_plain_line(self):
        body = "[Native backup](https://x.example/a)\n\n✓\n\n✗\n\n[Next](/n)\n"
        expect = {
            "rows": [
                {
                    "label": "Native backup",
                    "columns": ["A", "B"],
                    "values": ["yes", "no"],
                }
            ]
        }

        assert outcomes(expect, md(body))[0][2] == PASS

    def test_yaml_booleans_are_read_as_yes_and_no(self):
        # PyYAML reads unquoted yes/no in the manifest as True/False (YAML 1.1).
        expect = {
            "rows": [
                {
                    "label": "Backup files",
                    "columns": ["Standard", "Pro"],
                    "values": [False, True],
                }
            ]
        }

        assert outcomes(expect, md(self.TABLE))[0][2] == PASS

    def test_column_name_matches_whole_words_only(self):
        body = (
            "| Feature | ApexSQL Professional | Redgate Standard | Redgate Pro |\n"
            "|---|---|---|---|\n"
            "| Create rollback script | ✓ | | |\n"
        )
        expect = {
            "rows": [
                {
                    "label": "Create rollback script",
                    "columns": ["Professional", "Standard", "Pro"],
                    "values": ["yes", "no", "no"],
                }
            ]
        }

        assert outcomes(expect, md(body))[0][2] == PASS

    @pytest.mark.parametrize(
        ("cell", "value"),
        [
            ("Yes", "yes"),
            ("✔", "yes"),
            ("x", "yes"),
            ("![\\Yes](/i/yes.png)", "yes"),
            ("![](/images/features/bullet_edition.png)", "yes"),
            ('<img alt="Yes" src="yes.png">', "yes"),
            ("No", "no"),
            ("—", "no"),
            ("![No](/i/none.png)", "no"),
            ("", "no"),
            ("Contact sales", "other"),
        ],
    )
    def test_cell_markers(self, cell, value):
        body = f"| F | A |\n|---|---|\n| Row | {cell} |\n"
        expect = {"rows": [{"label": "Row", "columns": ["A"], "values": ["yes"]}]}

        assert outcomes(expect, md(body))[0][2] == (PASS if value == "yes" else FAIL)

    def test_missing_row_fails(self):
        expect = {"rows": [{"label": "Nowhere", "columns": ["A"], "values": ["yes"]}]}

        result = score(expect, md(self.TABLE), PAGE_URL)[0]

        assert result.outcome == FAIL
        assert result.detail == "row not found"

    def test_label_on_a_plain_line_reads_the_following_markers(self):
        body = (
            "SQL Server 2025\n\n![Yes](/yes.png)\n\n![No](/none.png)\n\nNext feature\n"
        )
        expect = {
            "rows": [
                {
                    "label": "SQL Server 2025",
                    "columns": ["Professional", "Standard"],
                    "values": ["yes", "no"],
                }
            ]
        }

        assert outcomes(expect, md(body))[0][2] == PASS

    def test_table_without_the_columns_in_its_header_fails(self):
        body = "| | |\n|---|---|\n| Row | ✓ |\n"
        expect = {"rows": [{"label": "Row", "columns": ["A"], "values": ["yes"]}]}

        result = score(expect, md(body), PAGE_URL)[0]

        assert result.outcome == FAIL
        assert "column A not in the table header" in result.detail


class TestMetadata:
    def test_compares_author_and_dates(self):
        extraction = md(
            "",
            metadata={
                "author": "Shlomi Noach; PlanetScale",
                "date_published": "2023-12-18T10:00:00Z",
            },
        )
        expect = {
            "metadata": {
                "author": "Shlomi Noach",
                "date_published": "2023-12-18",
                "date_modified": "2024-01-01",
            }
        }

        result = score(expect, extraction, PAGE_URL)

        assert [r.outcome for r in result] == [PASS, PASS, FAIL]
        assert result[2].detail == "not reported"

    def test_failure_detail_never_quotes_a_reported_author(self):
        extraction = md(
            "", metadata={"author": "Someone Else", "date_published": "2023-12-17"}
        )
        expect = {
            "metadata": {"author": "Shlomi Noach", "date_published": "2023-12-18"}
        }

        details = [r.detail for r in score(expect, extraction, PAGE_URL)]

        assert details == ["reported another value", "reported 2023-12-17"]

    def test_not_applicable_when_the_subject_reports_no_metadata(self):
        result = outcomes({"metadata": {"author": "A"}}, md("A"))

        assert result == [("metadata", "author", NOT_APPLICABLE)]


class TestDiagnostics:
    def test_not_applicable_for_plain_extractors(self):
        expect = {
            "diagnostic": "http_404",
            "diagnostics": ["image_evidence"],
            "diagnostics_for": {"https://example.com/x/": "http_404"},
            "discovery": {"min_pages": 2, "must_include": ["https://example.com/a"]},
        }

        assert {r[2] for r in outcomes(expect, md("body"))} == {NOT_APPLICABLE}

    def test_diagnostic_needs_the_code_and_no_content(self):
        expect = {"diagnostic": "http_404"}

        assert outcomes(expect, md("", diagnostics=("http_404",)))[0][2] == PASS
        assert outcomes(expect, md("Oops", diagnostics=("http_404",)))[0][2] == FAIL
        assert outcomes(expect, md("", diagnostics=()))[0][2] == FAIL

    def test_diagnostics_alongside_content(self):
        expect = {"diagnostics": ["image_evidence"]}

        assert (
            outcomes(expect, md("body", diagnostics=("image_evidence",)))[0][2] == PASS
        )

    def test_diagnostics_for_urls(self):
        expect = {"diagnostics_for": {"https://example.com/x/": "http_404"}}
        extraction = md("", url_diagnostics={"https://example.com/x/": ("http_404",)})

        assert outcomes(expect, extraction)[0][2] == PASS

    def test_no_content_from_applies_to_every_subject(self):
        expect = {"no_content_from": ["Just a moment"]}

        assert outcomes(expect, md("Just a moment..."))[0][2] == FAIL
        assert outcomes(expect, md(""))[0][2] == PASS


class TestDiscovery:
    def test_counts_distinct_pages_and_checks_urls(self):
        expect = {
            "discovery": {
                "min_pages": 2,
                "must_include": ["https://example.com/a"],
                "must_exclude": ["https://example.com/b.png"],
            }
        }
        extraction = md(
            "",
            pages=(
                "https://example.com/a",
                "https://example.com/a#x",
                "https://example.com/b.png",
            ),
        )

        assert [r[2] for r in outcomes(expect, extraction)] == [PASS, PASS, FAIL]
