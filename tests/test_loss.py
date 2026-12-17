import pytest

from tests.helpers import load_fixture
from webharvest.convert import Markdownify
from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import parse_fragment, serialise_elements
from webharvest.loss import DEFAULT_LOSS_DETECTOR


pytestmark = pytest.mark.unit


def check(html: str, markdown: str) -> tuple[Diagnostic, ...]:
    return DEFAULT_LOSS_DETECTOR.check(html, markdown)


class TestNoContent:
    @pytest.mark.parametrize("markdown", ["", " \n\t"])
    def test_empty_markdown_is_no_content(self, markdown):
        assert check("<main><p>Some text here</p></main>", markdown) == (
            Diagnostic(Code.NO_CONTENT, "the main content gave no Markdown"),
        )


class TestFaithfulMarkdown:
    def test_markdown_with_every_word_and_structure_has_no_diagnostic(self):
        html = (
            "<main><h1>Install</h1><p>Run the installer first.</p>"
            "<ul><li>Linux</li><li>macOS</li><li>Windows</li></ul></main>"
        )
        markdown = (
            "# Install\n\nRun the installer first.\n\n* Linux\n* macOS\n* Windows"
        )

        assert check(html, markdown) == ()


class TestTextCoverage:
    def test_markdown_missing_most_words_is_suspected_loss(self):
        html = (
            "<main><p>Alpha bravo charlie delta.</p>"
            "<p>Echo foxtrot golf hotel india juliet.</p></main>"
        )

        assert check(html, "Alpha bravo charlie delta.") == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.40"),
        )

    def test_coverage_is_floored_exactly(self):
        # 29 of 100 words: 0.29, which a float times 100 floors to 0.28.
        html = "<p>" + " ".join(["kept"] * 29 + ["lost"] * 71) + "</p>"

        assert check(html, "kept") == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.29"),
        )

    def test_coverage_is_floored_so_it_never_reads_as_the_threshold(self):
        # 8 of 9 words: 0.889, written 0.88 rather than rounded up to 0.89.
        html = "<p>Alpha bravo charlie delta echo foxtrot golf hotel india.</p>"

        assert check(html, "Alpha bravo charlie delta echo foxtrot golf hotel") == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.88"),
        )

    def test_words_are_counted_as_often_as_they_occur(self):
        # "alpha" five times out of ten words is half the text.
        html = "<p>Alpha alpha alpha alpha alpha bravo charlie delta echo golf</p>"

        assert check(html, "Bravo charlie delta echo golf") == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.50"),
        )

    def test_words_are_compared_regardless_of_case_and_markup(self):
        html = "<p><b>Data</b>base <i>MIGRATION</i> scripts_folder</p>"

        assert check(html, r"**Data**base *migration* scripts\_folder") == ()

    def test_short_words_and_numbers_do_not_count(self):
        html = "<p>Version 2.4.0 of the app is out now</p>"

        assert check(html, "Version") == ()

    def test_text_a_reader_does_not_see_does_not_count(self):
        html = (
            "<p>Visible</p><script>var tracking = true;</script>"
            "<style>.hidden { display: none }</style><noscript>Enable scripts</noscript>"
        )

        assert check(html, "Visible") == ()

    def test_words_of_link_and_image_urls_do_not_cover_missing_text(self):
        html = '<p><a href="https://example.com/setup">Setup</a> Installation guide</p>'

        assert check(html, "[Setup](https://example.com/installation-guide)") == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.33"),
        )

    def test_a_main_content_without_words_has_no_coverage_to_judge(self):
        assert check("<main><p>12 34</p></main>", "12") == ()


def items(count: int) -> str:
    return "".join(f"<li>Item {n}</li>" for n in range(count))


def rows(count: int) -> str:
    return "".join(f"<tr><td>Item {n}</td></tr>" for n in range(count))


class TestStructuralCounts:
    def test_list_items_written_as_plain_lines_are_suspected_loss(self):
        html = f"<ul>{items(4)}</ul>"

        assert check(html, "Item 0\nItem 1\nItem 2\nItem 3") == (
            Diagnostic(Code.SUSPECTED_LOSS, "li 4→0"),
        )

    @pytest.mark.parametrize(
        ("html", "markdown", "detail"),
        [
            (
                "<h2>Alpha</h2><h3>Bravo</h3><h6>Charlie</h6>",
                "## Alpha\n\nBravo\n\nCharlie",
                "h1-h6 3→1",
            ),
            (
                (
                    '<p><img src="a.png" alt="Alpha"> <img src="b.png" alt="Bravo">'
                    ' <img src="c.png" alt="Charlie"></p>'
                ),
                "Alpha Bravo Charlie",
                "img 3→0",
            ),
            (f"<table>{rows(3)}</table>", "Item 0 Item 1 Item 2", "tr 3→0"),
            (
                "<pre>Alpha</pre><pre>Bravo</pre><pre>Charlie</pre>",
                "Alpha\n\nBravo\n\n```\nCharlie\n```",
                "pre 3→1",
            ),
        ],
    )
    def test_each_structure_is_counted(self, html, markdown, detail):
        assert check(html, markdown) == (Diagnostic(Code.SUSPECTED_LOSS, detail),)

    def test_fewer_elements_than_the_minimum_are_not_judged(self):
        assert check(f"<ul>{items(2)}</ul>", "Item 0\nItem 1") == ()

    def test_losing_half_is_not_enough(self):
        markdown = "* Item 0\n* Item 1\nItem 2\nItem 3"

        assert check(f"<ul>{items(4)}</ul>", markdown) == ()

    def test_more_in_the_markdown_than_in_the_source_is_no_loss(self):
        assert (
            check(f"<ul>{items(3)}</ul>", "* Item 0\n* Item 1\n* Item 2\n* Extra") == ()
        )

    def test_every_failed_check_in_a_fixed_order(self):
        html = (
            "<h2>Alpha</h2><h2>Bravo</h2><h2>Charlie</h2>"
            f"<ul>{items(3)}</ul><p>Delta echo foxtrot golf hotel india juliet</p>"
        )
        # 3 of 13 words: alpha, bravo, charlie; item (3 times) and the rest are lost.

        assert check(html, "Alpha Bravo Charlie") == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.23; h1-h6 3→0; li 3→0"),
        )


class TestWhatMarkdownCannotHold:
    def test_headings_in_links_are_not_counted(self):
        # pgCompare pricing (corpus): use-case cards are links that hold a heading;
        # markdownify writes the heading's text inside the link.
        cards = "".join(
            f'<a href="/{n}"><div><h3>Use case {n}</h3><p>Do more</p></div></a>'
            for n in range(8)
        )
        html = f"<h2>Pricing</h2>{cards}<h2>Plans</h2>"
        markdown = "## Pricing\n\n" + "\n\n".join(
            f"[### Use case {n}\n\nDo more](/{n})" for n in range(8)
        )

        assert check(html, markdown + "\n\n## Plans") == ()

    def test_lists_and_code_in_table_cells_are_not_counted(self):
        html = (
            f"<table><tr><td><ul>{items(3)}</ul></td>"
            "<td><pre>a</pre><pre>b</pre><pre>c</pre></td></tr></table>"
        )

        assert (
            check(html, "|  |  |\n| --- | --- |\n| Item 0 Item 1 Item 2 | a b c |")
            == ()
        )

    def test_rows_of_a_table_in_a_cell_are_not_counted(self):
        html = f"<table><tr><td><table>{rows(3)}</table></td></tr></table>"

        assert check(html, "| Item 0 Item 1 Item 2 |") == ()

    def test_lists_in_a_link_are_not_counted(self):
        html = f'<a href="/more"><ul>{items(3)}</ul></a>'

        assert check(html, "[Item 0 Item 1 Item 2](/more)") == ()

    def test_what_a_code_block_holds_is_code(self):
        # Redgate SCO, rendered (corpus): a highlighter numbers the code's lines
        # with an <ol> inside the <pre>.
        html = (
            f"<pre><ol>{items(3)}</ol><h3>Alpha</h3><h3>Bravo</h3><h3>Charlie</h3>"
            '<img src="a.png"><img src="b.png"><img src="c.png"></pre>'
        )

        markdown = "```\nItem 0\nItem 1\nItem 2\nAlpha\nBravo\nCharlie\n```"

        assert check(html, markdown) == ()

    def test_images_are_counted_wherever_markdown_holds_them(self):
        # ApexSQL KB (corpus): tip icons in a <div> in a table cell, which
        # markdownify 1.2.4 alone writes as their alt.
        cells = "".join(
            f'<tr><td><div><img src="tip.png" alt="Quick tip icon"></div>Tip {n}</td></tr>'
            for n in range(3)
        )
        markdown = "\n".join(f"| Quick tip icon Tip {n} |" for n in range(3))

        assert check(f"<table>{cells}</table>", markdown) == (
            Diagnostic(Code.SUSPECTED_LOSS, "img 3→0"),
        )


class TestLossesSeen:
    """A hand-reduced fixture of each loss seen on the corpus (ticket 06, §8)."""

    def test_xberg_dropping_an_aspnet_form_is_no_content(self):
        html = load_fixture("form-content-loss", "apexsql-aspnet-form.html")
        # What xberg does: drop every <form> with its content.
        main_content = parse_fragment(html)
        for form in main_content.iter("form"):
            form.drop_tree()

        assert Markdownify().convert(serialise_elements([main_content])) == ""
        assert [d.code for d in check(html, "")] == [Code.NO_CONTENT]
        assert check(html, Markdownify().convert(html)) == ()

    def test_a_trailing_section_omitted_is_suspected_loss(self):
        html = load_fixture("trailing-section-loss", "pgdiff-whats-new.html")
        # What trafilatura kept of pg-diff: everything up to the "What's new ?" changelog.
        markdown = (
            "### Team workflow\n\n"
            "1. Create your patch with pg-diff on db **app\\_db\\_dev**\n"
            "2. Commit your patch file within your code changes\n"
            "3. Run a migration to db **app\\_db** using the **-mt** option\n\n"
            "### Problems or missing feature?\n\n"
            "As any other software, this library can be improved, so please open an"
            " issue on github [here](https://github.com/michaelsogos/pg-diff/issues)."
        )

        # Counted by hand: 36 of the 71 words are kept (0.507); 2 of the 5
        # headings and 3 of the 8 list items.
        assert check(html, markdown) == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.50; h1-h6 5→2; li 8→3"),
        )

    def test_a_dropped_link_list_is_suspected_loss(self):
        html = load_fixture("list-loss", "devart-link-list.html")
        # What trafilatura kept of Devart's page: the sentences, not the list.
        markdown = (
            "## Setting data sources\n\n"
            "The following types of data source can be compared:\n\n"
            "You can select a data source from a **Type** drop-down list."
        )

        # Counted by hand: 6 of the 23 words are lost (database, backup, snapshot,
        # scripts, folder, control): 17/23 = 0.739.
        assert check(html, markdown) == (
            Diagnostic(Code.SUSPECTED_LOSS, "text coverage 0.73; li 5→0"),
        )

    def test_a_table_written_as_loose_lines_is_suspected_loss(self):
        html = load_fixture("table-dropped", "apexsql-kb-switch-table.html")
        # What htmd wrote of ApexSQL KB's switches: every word, no table.
        markdown = (
            "**Connection switches**\n\n"
            "/server1 \n\n"
            "Specifies server and instance name of the source SQL/MySQL instance  \n"
            " Alias: /s1  \n"
            " Format: /server1:server\\_name\\[\\\\instance\\_name\\]\n\n"
            "/server2 \n\n"
            "Specifies server and instance name of the destination SQL/MySQL instance  \n"
            " Alias: /s2  \n"
            " Format: /server2:server\\_name\\[\\\\instance\\_name\\]\n\n"
            "/database1\n\n"
            "Specifies the name of the source database  \n"
            " Alias: /d1  \n"
            " Format: /database1:SourceDatabaseName"
        )

        # Text coverage 1: only the count sees the loss (ticket 06, §8).
        assert check(html, markdown) == (Diagnostic(Code.SUSPECTED_LOSS, "tr 3→0"),)


class TestEmptyElements:
    """markdownify writes nothing for an empty list item or code block."""

    def test_empty_list_items_are_not_counted(self):
        html = "<ul><li></li><li> </li><li>&nbsp;</li><li><br></li><li>Real</li></ul>"

        assert check(html, "* Real") == ()

    def test_a_list_item_with_an_image_only_is_counted(self):
        html = "<ul>" + '<li><img src="a.png"></li>' * 3 + "</ul>"

        assert check(html, "No images") == (
            Diagnostic(Code.SUSPECTED_LOSS, "li 3→0; img 3→0"),
        )

    def test_empty_code_blocks_are_not_counted(self):
        assert check("<pre></pre><pre></pre><pre></pre><p>Text</p>", "Text") == ()

    def test_a_code_block_of_whitespace_is_counted(self):
        # markdownify writes it as an empty fenced block.
        html = "<pre> </pre><pre> </pre><pre> </pre><p>Text</p>"

        assert check(html, "Text") == (Diagnostic(Code.SUSPECTED_LOSS, "pre 3→0"),)


class TestMarkdownSyntax:
    @pytest.mark.parametrize(
        "markdown",
        [
            "- Item 0\n+ Item 1\n* Item 2",
            "1. Item 0\n2) Item 1\n10. Item 2",
            "* Item 0\n  * Item 1\n    * Item 2",
        ],
    )
    def test_list_items_are_bulleted_or_numbered_at_any_depth(self, markdown):
        assert check(f"<ul>{items(3)}</ul>", markdown) == ()

    def test_a_quote_may_hold_list_items_table_rows_and_code(self):
        # Devart (corpus): a note in a <blockquote> lists the other dbForge tools.
        html = (
            f"<blockquote><ul>{items(3)}</ul><table>{rows(3)}</table>"
            "<pre>a</pre><pre>## b</pre><pre>c</pre></blockquote>"
        )
        markdown = (
            "> * Item 0\n> * Item 1\n>* Item 2\n>\n"
            "> | Item 0 |\n> | --- |\n> | Item 1 |\n> | Item 2 |\n>\n"
            "> ```\n> a\n> ```\n> ```\n> ## b\n> ```\n>> ```\n>> c\n>> ```"
        )

        assert check(html, markdown) == ()

    def test_a_heading_may_open_a_list_item_or_a_quote(self):
        html = "<h3>Alpha</h3><h3>Bravo</h3><h3>Charlie</h3>"

        assert check(html, "* ### Alpha\n> ### Bravo\n\n### Charlie") == ()

    def test_a_heading_may_be_indented(self):
        # pg_dump's docs (corpus): markdownify indents a heading in a <dd>.
        html = "<dl><dt>Term</dt><dd><h3>Alpha</h3><h3>Bravo</h3><h3>Charlie</h3></dd></dl>"

        assert (
            check(html, "Term\n:   ### Alpha\n\n    ### Bravo\n\n    ### Charlie") == ()
        )

    def test_a_hash_without_a_space_is_no_heading(self):
        html = "<h3>Alpha</h3><h3>Bravo</h3><h3>Charlie</h3>"

        assert check(html, "#Alpha\n\n#Bravo\n\n### Charlie") == (
            Diagnostic(Code.SUSPECTED_LOSS, "h1-h6 3→1"),
        )

    def test_a_table_rows_delimiter_is_no_row(self):
        html = (
            "<table><tr><th>A</th></tr><tr><td>B</td></tr><tr><td>C</td></tr></table>"
        )

        assert check(html, "| A |\n| --- |\n| B |") == ()

    def test_an_indented_table_row_is_a_row(self):
        html = f"<ul><li>List<table>{rows(3)}</table></li></ul>"

        assert check(html, "* List\n\n  | Item 0 |\n  | Item 1 |\n  | Item 2 |") == ()

    def test_markup_inside_a_code_block_is_code(self):
        html = f"<h2>Alpha</h2><ul>{items(3)}</ul><pre>x</pre>"
        markdown = "```\n## Alpha\n* Item 0\n* Item 1\n* Item 2\n![x](y)\n```"

        assert check(html, markdown) == (Diagnostic(Code.SUSPECTED_LOSS, "li 3→0"),)

    def test_a_code_block_may_be_fenced_with_tildes_and_longer_fences(self):
        html = "<pre>a</pre><pre>b</pre><pre>c</pre>"

        assert check(html, "~~~\na\n~~~\n\n````\n```\nb\n````\n\n```sql\nc\n```") == ()

    def test_a_code_block_may_open_a_list_item(self):
        # markdownify writes a <pre> that is an item's first child on its line.
        html = (
            "<ol><li><pre># one\n# two\n# three</pre></li></ol>"
            f"<h2>Alpha</h2><h2>Bravo</h2><h2>Charlie</h2><ul>{items(3)}</ul>"
        )
        markdown = (
            "1. ```\n   # one\n   # two\n   # three\n   ```\n\n"
            "## Alpha\n\n## Bravo\n\n## Charlie\n\n* Item 0\n* Item 1\n* Item 2"
        )

        assert check(html, markdown) == ()

    def test_a_list_may_open_a_list_item(self):
        # markdownify writes a list that is an item's first child on its line.
        html = "<ul><li><ul><li><ul><li>Deep item</li></ul></li></ul></li></ul>"

        assert check(html, "* + - Deep item") == ()

    def test_an_escaped_marker_is_text(self):
        html = f"<p>2019. Alpha</p><p># Bravo</p><p>- Charlie</p><ul>{items(3)}</ul>"
        markdown = "2019\\. Alpha\n\n\\# Bravo\n\n\\- Charlie\n\nItem 0 Item 1 Item 2"

        assert check(html, markdown) == (Diagnostic(Code.SUSPECTED_LOSS, "li 3→0"),)
