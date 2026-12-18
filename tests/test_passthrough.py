import pytest

from webharvest.diagnostics import Code
from webharvest.metadata import Metadata
from webharvest.passthrough import passthrough


pytestmark = pytest.mark.unit

README = "# webharvest\n\nHarvests pages.\n"


def markdown(text: str, media_type: str = "text/plain") -> str:
    return passthrough(text, media_type).markdown


def title(text: str) -> str | None:
    return passthrough(text, "text/markdown").metadata.title


class TestKeptAsServed:
    def test_the_text_is_kept_as_it_was_served(self):
        text = "  indented first line\n\n* not a list? <b>raw</b> [rel](./a.md)\n"

        assert markdown(text) == text

    @pytest.mark.parametrize("newline", ["\r\n", "\r"])
    def test_line_endings_become_line_feeds(self, newline):
        assert markdown(f"a{newline}b{newline}") == "a\nb\n"

    @pytest.mark.parametrize("text", ["a", "a\n", "a\n\n\n"])
    def test_the_text_ends_with_exactly_one_newline(self, text):
        assert markdown(text) == "a\n"

    def test_a_byte_order_mark_is_removed(self):
        assert markdown("\ufeffa\n") == "a\n"

    def test_the_extractor_names_the_media_type(self):
        assert passthrough(README, "text/x-markdown").extractor == (
            "passthrough(text/x-markdown)"
        )

    def test_a_text_page_has_no_diagnostics(self):
        assert passthrough(README, "text/plain").diagnostics == ()


class TestOwnFrontmatter:
    def test_the_document_frontmatter_is_fenced_as_yaml(self):
        text = "---\ntitle: Home\nurl: /home\n---\n\n<HomePage />\n"

        assert markdown(text) == (
            "```yaml\n---\ntitle: Home\nurl: /home\n---\n```\n\n<HomePage />\n"
        )

    def test_a_block_closed_by_dots_is_fenced(self):
        assert (
            markdown("---\na: 1\n...\nText\n") == "```yaml\n---\na: 1\n...\n```\nText\n"
        )

    def test_a_block_with_a_fence_inside_gets_a_longer_fence(self):
        text = "---\nexample: |\n  ```\n  code\n  ```\n---\nText\n"

        assert markdown(text).startswith("````yaml\n---\n")
        assert "\n---\n````\nText\n" in markdown(text)

    @pytest.mark.parametrize(
        "text",
        [
            "\n---\na: 1\n---\nText\n",  # not on the first line
            "---\na: 1\nText with no closing line\n",
            "----\na: 1\n----\nText\n",
            "--- a\nb\n---\nText\n",
            "Text\n---\na: 1\n---\n",
        ],
    )
    def test_anything_else_is_not_a_frontmatter(self, text):
        assert "```" not in markdown(text)

    def test_line_endings_are_normalised_before_the_frontmatter_is_read(self):
        assert markdown("---\r\na: 1\r\n---\r\nText\r\n") == (
            "```yaml\n---\na: 1\n---\n```\nText\n"
        )


class TestTitle:
    @pytest.mark.parametrize(
        ("line", "expected"),
        [
            ("title: Getting started", "Getting started"),
            ('title: "Intro: \\"quoted\\""', 'Intro: "quoted"'),
            ("title: 'It''s here'", "It's here"),
            ("title: Plain # a comment", "Plain"),
            ("title:   Café  ", "Café"),
            # An escape JSON does not know: the quoted text as it is.
            ('title: "C:\\path\\x"', "C:\\path\\x"),
        ],
    )
    def test_the_title_key_of_the_document_frontmatter(self, line, expected):
        assert title(f"---\nurl: /x\n{line}\n---\n# Heading\n") == expected

    @pytest.mark.parametrize(
        "line", ["title:", "  title: Nested", "subtitle: No", "title: >-", "title: |"]
    )
    def test_without_a_readable_title_key_the_heading_is_the_title(self, line):
        assert title(f"---\nparent:\n{line}\n---\n\n# Heading\n") == "Heading"

    @pytest.mark.parametrize(
        ("first_line", "expected"),
        [
            ("# webharvest", "webharvest"),
            ("#   Spaced   ", "Spaced"),
            ("# Closed ##", "Closed"),
            ("   # Indented three", "Indented three"),
        ],
    )
    def test_a_first_line_atx_heading_is_the_title(self, first_line, expected):
        assert title(f"{first_line}\n\nText.\n") == expected

    def test_the_heading_text_is_kept_as_written(self):
        assert title("# [Creating projects](#creating-projects)\n") == (
            "[Creating projects](#creating-projects)"
        )

    def test_blank_lines_before_the_heading_are_skipped(self):
        assert title("\n\n# Late\n") == "Late"

    @pytest.mark.parametrize(
        "notice",
        [
            "> ## Documentation Index\n> Fetch the index at: /llms.txt\n",
            "> Note for AI agents: report problems.\n",
            "   > Indented three\n>\n",
        ],
    )
    def test_quoted_lines_before_the_heading_are_skipped(self, notice):
        assert title(f"{notice}\n# Overview\n\nText.\n") == "Overview"

    def test_a_frontmatter_without_title_and_a_notice_before_the_heading(self):
        # Mintlify's .md twins (code.claude.com, 2026-12-18).
        text = (
            "---\nagent:\n  method: GET\n---\n\n"
            "> ## Documentation Index\n> Fetch it at: /docs/llms.txt\n\n"
            "# Overview\n\n> A summary.\n"
        )

        assert title(text) == "Overview"

    @pytest.mark.parametrize(
        "text",
        [
            "Intro\n\n# Later heading\n",
            "> A notice\nlazily continued\n\n# Later heading\n",
            "> Notice\n\n## Section\n\n# Later heading\n",
            "    > Indented code\n# Later heading\n",
            "## Second level\n",
            "#NoSpace\n",
            "    # Indented code\n",
            "#\n",
            "Title\n=====\n",
        ],
    )
    def test_otherwise_there_is_no_title(self, text):
        assert title(text) is None

    def test_only_the_title_is_declared(self):
        assert passthrough(README, "text/plain").metadata == Metadata(
            title="webharvest"
        )


class TestNoContent:
    @pytest.mark.parametrize("text", ["", "\n\n", " \t\n \r\n", "\ufeff"])
    def test_an_empty_or_blank_text_has_no_content(self, text):
        extraction = passthrough(text, "text/plain")

        assert [d.code for d in extraction.diagnostics] == [Code.NO_CONTENT]
        assert extraction.markdown == ""

    def test_a_text_holding_only_its_frontmatter_has_no_content(self):
        extraction = passthrough("---\ntitle: Empty\n---\n\n", "text/markdown")

        assert [d.code for d in extraction.diagnostics] == [Code.NO_CONTENT]
        assert "frontmatter" in extraction.diagnostics[0].detail
