import pytest

from bench.model import METADATA_FIELDS, Extraction
from bench.scoring import (
    FAIL,
    METADATA_RULES,
    NOT_APPLICABLE,
    PASS,
    not_applicable,
    score,
)


pytestmark = pytest.mark.unit

PAGE_URL = "https://example.com/docs/page.html"


def outcomes(expect: dict, extraction: Extraction) -> list[tuple[str, str, str]]:
    return [(a.key, a.target, a.outcome) for a in score(expect, extraction, PAGE_URL)]


def md(markdown: str, **kwargs) -> Extraction:
    return Extraction(markdown=markdown, **kwargs)


class TestPlainMatching:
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

    def test_alt_uses_plain_matching_on_both_sides(self):
        # Review finding 5: the wanted alt was compared without plain matching.
        expect = {"images": [{"alt": "lock_modes  table ", "src": "/x.png"}]}

        assert outcomes(expect, md("![lock\\_modes\ntable](/x.png)"))[0][2] == PASS

    @pytest.mark.parametrize(
        "markdown",
        [
            # Review finding 6: the src stopped at the first ")".
            "![A](/img/a_(1).png)",
            '![A](/img/a_(1).png "title")',
            "![A](</img/a_(1).png>)",
            "[![A](/img/a_(1).png)](/img/a_(1).png)",
        ],
    )
    def test_src_with_balanced_parentheses(self, markdown):
        expect = {"images": [{"alt": "A", "src": "https://example.com/img/a_(1).png"}]}

        assert outcomes(expect, md(markdown))[0][2] == PASS

    def test_src_in_angle_brackets_may_hold_spaces(self):
        expect = {"images": [{"alt": "A", "src": "https://example.com/img/a b.png"}]}

        assert outcomes(expect, md("![A](</img/a b.png>)"))[0][2] == PASS

    def test_image_inside_a_link(self):
        expect = {"images": [{"alt": "A", "src": "https://example.com/x.png?2"}]}

        assert outcomes(expect, md("[![A](/x.png?2)](/x.png)"))[0][2] == PASS

    def test_a_relative_src_on_an_archived_page_keeps_the_archived_url(self):
        # urllib's urljoin drops the "//" of the URL a Wayback path embeds.
        archived = (
            "https://web.archive.org/web/2022id_/https://www.apexsql.com/diff.aspx"
        )
        src = "https://web.archive.org/web/2022id_/https://www.apexsql.com/images/a.png"
        expect = {"images": [{"alt": "A", "src": src}]}

        result = score(expect, md("![A](images/a.png)"), archived)

        assert [a.outcome for a in result] == [PASS]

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

    @pytest.mark.parametrize(
        "markdown",
        [
            # Review finding 4: emphasis inside the link text was compared.
            "[**Scripts Folder**](#scripts)",
            "[`Scripts` *Folder*](#scripts)",
            "[Scripts\nFolder](#scripts)",
        ],
    )
    def test_text_is_compared_as_visible_text(self, markdown):
        expect = {"links": [{"href": "#scripts", "text": "Scripts Folder"}]}

        assert outcomes(expect, md(markdown))[0][2] == PASS

    def test_href_with_balanced_parentheses(self):
        # Review finding 6: the href stopped at the first ")".
        expect = {"links": [{"href": "https://en.wikipedia.org/wiki/Diff_(Unix)"}]}

        markdown = "[diff](https://en.wikipedia.org/wiki/Diff_(Unix))"

        assert outcomes(expect, md(markdown))[0][2] == PASS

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

    def test_language_is_the_first_word_of_the_info_string(self):
        # Review finding 7: the README said "the info string must be lang".
        body = '```sql title="setup.sql" {.numberLines}\nselect 1;\n```\n'
        expect = {"code_blocks": [{"lang": "sql", "contains": "select 1;"}]}

        assert outcomes(expect, md(body))[0][2] == PASS

    @pytest.mark.parametrize("info", ["SQL", "postgresql", "sql-template", ""])
    def test_language_must_be_that_word_exactly(self, info):
        body = f"```{info}\nselect 1;\n```\n"
        expect = {"code_blocks": [{"lang": "sql", "contains": "select 1;"}]}

        assert outcomes(expect, md(body))[0][2] == FAIL

    def test_fence_indented_inside_a_list_item(self):
        # Review finding 6: fences indented 4+ spaces were not read.
        body = "1. Run:\n\n    ```sql\n    select 1;\n    ```\n"
        expect = {"code_blocks": [{"lang": "sql", "contains": "select 1;"}]}

        assert outcomes(expect, md(body))[0][2] == PASS

    def test_text_outside_a_fence_does_not_count(self):
        expect = {"code_blocks": [{"contains": "apgdiff --ignore"}]}

        assert outcomes(expect, md("run apgdiff --ignore now"))[0][2] == FAIL


class TestRows:
    TABLE = (
        "| Feature | Standard | Pro |\n"
        "| --- | --- | --- |\n"
        "| Backup files | | ![Yes](/img/yes.png) |\n"
    )

    def test_passes_when_every_column_matches(self):
        expect = {
            "rows": [
                {
                    "label": "Backup files",
                    "columns": ["Standard", "Pro"],
                    "values": ["no", "yes"],
                }
            ]
        }

        assert outcomes(expect, md(self.TABLE)) == [("rows", "Backup files", PASS)]

    def test_fails_naming_each_wrong_column(self):
        expect = {
            "rows": [
                {
                    "label": "Backup files",
                    "columns": ["Standard", "Pro"],
                    "values": ["yes", "yes"],
                }
            ]
        }

        result = score(expect, md(self.TABLE), PAGE_URL)[0]

        assert result.outcome == FAIL
        assert result.detail == "Standard: got no, want yes"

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

    def test_a_row_that_cannot_be_read_fails_with_the_reason(self):
        expect = {"rows": [{"label": "Nowhere", "columns": ["Pro"], "values": ["yes"]}]}

        result = score(expect, md(self.TABLE), PAGE_URL)[0]

        assert result.outcome == FAIL
        assert result.detail == "row not found"


class TestMetadata:
    def test_compares_author_and_dates(self):
        extraction = md(
            "",
            metadata={
                "author": "Shlomi Noach; PlanetScale",
                "date_published": "2023-12-18T10:00:00Z",
                "date_modified": "",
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

    def test_a_title_must_equal_the_expected_one(self):
        extraction = md("", metadata={"title": "Getting  Started"})

        assert outcomes({"metadata": {"title": "Getting Started"}}, extraction) == [
            ("metadata", "title", PASS)
        ]

    def test_a_title_that_only_contains_the_expected_one_fails(self):
        extraction = md("", metadata={"title": "Getting Started with Supabase"})

        result = score({"metadata": {"title": "Getting Started"}}, extraction, PAGE_URL)

        assert [(r.outcome, r.detail) for r in result] == [
            (FAIL, "reported another value")
        ]

    @pytest.mark.parametrize(("reported", "expected"), [("", PASS), ("uv", FAIL)])
    def test_an_empty_title_expects_none(self, reported, expected):
        extraction = md("", metadata={"title": reported})

        assert outcomes({"metadata": {"title": ""}}, extraction) == [
            ("metadata", "title", expected)
        ]

    def test_every_metadata_field_has_a_rule(self):
        assert tuple(METADATA_RULES) == METADATA_FIELDS

    def test_not_applicable_for_a_field_the_subject_cannot_produce(self):
        # Review finding 8: a field missing from the metadata dict scored fail.
        extraction = md("", metadata={"date_published": "2023-12-18"})
        expect = {"metadata": {"author": "A", "date_published": "2023-12-18"}}

        assert outcomes(expect, extraction) == [
            ("metadata", "author", NOT_APPLICABLE),
            ("metadata", "date_published", PASS),
        ]

    def test_not_applicable_when_the_subject_reports_no_metadata(self):
        result = outcomes({"metadata": {"author": "A"}}, md("A"))

        assert result == [("metadata", "author", NOT_APPLICABLE)]


class TestDiagnostics:
    def test_not_applicable_for_plain_extractors(self):
        expect = {
            "diagnostic": "http_error",
            "diagnostics": ["image_evidence"],
            "diagnostics_for": {"https://example.com/x/": "http_error"},
            "discovery": {"min_pages": 2, "must_include": ["https://example.com/a"]},
        }

        assert {r[2] for r in outcomes(expect, md("body"))} == {NOT_APPLICABLE}

    def test_diagnostic_needs_the_code_and_no_content(self):
        expect = {"diagnostic": "http_error"}

        assert outcomes(expect, md("", diagnostics=("http_error",)))[0][2] == PASS
        assert outcomes(expect, md("Oops", diagnostics=("http_error",)))[0][2] == FAIL
        assert outcomes(expect, md("", diagnostics=()))[0][2] == FAIL

    def test_diagnostics_alongside_content(self):
        expect = {"diagnostics": ["image_evidence"]}

        assert (
            outcomes(expect, md("body", diagnostics=("image_evidence",)))[0][2] == PASS
        )

    def test_diagnostics_for_urls(self):
        expect = {"diagnostics_for": {"https://example.com/x/": "http_error"}}
        extraction = md("", url_diagnostics={"https://example.com/x/": ("http_error",)})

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

    def test_must_exclude_fails_on_a_url_recorded_without_content(self):
        # pgmig's regression: a URL fetched and failed is part of the harvest too.
        expect = {
            "discovery": {
                "min_pages": 1,
                "must_exclude": ["https://example.com/configuration/"],
            }
        }
        extraction = md(
            "",
            pages=("https://example.com/en/",),
            url_diagnostics={
                "https://example.com/en/": (),
                "https://example.com/configuration/": ("http_error",),
            },
        )

        assert outcomes(expect, extraction)[1][2] == FAIL

    def test_must_exclude_passes_on_a_url_the_crawl_never_recorded(self):
        expect = {
            "discovery": {"min_pages": 1, "must_exclude": ["https://example.com/a.png"]}
        }
        extraction = md(
            "",
            pages=("https://example.com/",),
            url_diagnostics={"https://example.com/": ()},
        )

        assert outcomes(expect, extraction)[1][2] == PASS

    def test_min_pages_and_must_include_count_harvested_pages_only(self):
        expect = {
            "discovery": {"min_pages": 2, "must_include": ["https://example.com/b"]}
        }
        extraction = md(
            "",
            pages=("https://example.com/a",),
            url_diagnostics={
                "https://example.com/a": (),
                "https://example.com/b": ("http_error",),
            },
        )

        assert [r[2] for r in outcomes(expect, extraction)] == [FAIL, FAIL]


class TestNotApplicable:
    def test_every_expected_item_is_not_applicable(self):
        expect = {
            "contains": ["Overview", "Install"],
            "metadata": {"title": "Overview"},
            "diagnostic": "no_content",
        }

        assert [(a.target, a.outcome) for a in not_applicable(expect, PAGE_URL)] == [
            ("Overview", NOT_APPLICABLE),
            ("Install", NOT_APPLICABLE),
            ("title", NOT_APPLICABLE),
            ("no_content", NOT_APPLICABLE),
        ]
