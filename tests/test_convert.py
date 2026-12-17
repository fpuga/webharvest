import sys
from importlib.metadata import version

import pytest
from bs4 import BeautifulSoup, Tag

from webharvest.convert import ConversionError, Markdownify, code_language


pytestmark = pytest.mark.unit


def _pre(html: str) -> Tag:
    pre = BeautifulSoup(html, "html.parser").find("pre")
    assert isinstance(pre, Tag)
    return pre


class TestCodeLanguage:
    @pytest.mark.parametrize(
        ("html", "language"),
        [
            (
                '<pre class="chroma"><code class="language-csharp">x</code></pre>',
                "csharp",
            ),
            (
                '<pre class="prism-code language-sql codeBlock"><code>x</code></pre>',
                "sql",
            ),
            ('<pre><code class="hljs lang-python">x</code></pre>', "python"),
        ],
    )
    def test_reads_the_language_class_of_the_pre_or_its_code(self, html, language):
        assert code_language(_pre(html)) == language

    @pytest.mark.parametrize(
        "html",
        [
            '<pre class="chroma"><code class="codeBlockLines">x</code></pre>',
            '<pre class="no-language-x">x</pre>',
            "<pre>x</pre>",
        ],
    )
    def test_no_language_class_is_no_language(self, html):
        assert code_language(_pre(html)) == ""


class TestMarkdownify:
    def test_headings_are_atx(self):
        assert Markdownify().convert("<h2>Setup</h2><p>Run it.</p>") == (
            "## Setup\n\nRun it."
        )

    def test_scripts_and_styles_are_dropped(self):
        html = "<p>Text</p><script>track()</script><style>p { color: red }</style>"

        assert Markdownify().convert(html) == "Text"

    def test_images_in_table_cells_are_kept(self):
        html = (
            "<table><tr><th>Feature</th><th>Pro</th></tr>"
            '<tr><td>Diff</td><td><img src="/yes.gif" alt="yes"></td></tr></table>'
        )

        assert "![yes](/yes.gif)" in Markdownify().convert(html)

    def test_an_image_deeper_in_a_table_cell_is_kept(self):
        # ApexSQL KB (corpus): markdownify alone writes only the alt of an image
        # that is not the cell's own child (ticket 28).
        html = (
            "<table><tr><th>Switch</th></tr>"
            '<tr><td><div><img src="/tip.png" alt="Tip"></div> Use quotes</td></tr></table>'
        )

        assert "| ![Tip](/tip.png) Use quotes |" in Markdownify().convert(html)

    def test_an_image_in_a_heading_is_kept(self):
        html = '<h3><img src="/logo.png" alt="Logo"> Title</h3>'

        assert Markdownify().convert(html) == "### ![Logo](/logo.png) Title"

    @pytest.mark.parametrize(
        ("html", "markdown"),
        [
            ("<p>2019. A good year</p>", "2019\\. A good year"),
            ("<p>3) Third</p>", "3\\) Third"),
            ("<p># of users</p>", "\\# of users"),
            ("<p>- dash</p>", "\\- dash"),
            ("<p>One\n---</p>", "One\n\\---"),
            ("<p>One\n===</p>", "One\n\\==="),
            ("<p>+ plus</p>", "\\+ plus"),
            ("<p>&gt; quoted</p>", "\\> quoted"),
            ("<p>| piped</p>", "\\| piped"),
            ("<p>```fenced</p>", "\\```fenced"),
            ("<p>~~~ fenced</p>", "\\~~~ fenced"),
        ],
    )
    def test_text_that_would_open_a_block_is_escaped(self, html, markdown):
        # markdownify writes it as is: a reader, and the loss detector, would
        # read a list, a heading, a quote, a table row or a code block (ticket 28).
        assert Markdownify().convert(html) == markdown

    @pytest.mark.parametrize(
        ("html", "markdown"),
        [
            ("<p>One<br>2. Two</p>", "One  \n2\\. Two"),
            ("<p>One\n- Two</p>", "One\n\\- Two"),
            ("<div><p>One</p>2. Two</div>", "One\n\n2\\. Two"),
            ("<p><span>2. Two</span></p>", "2\\. Two"),
            ("<div><main><p>One</p></main>2. Two</div>", "One\n\n2\\. Two"),
            ("<ul><li>2019. A good year</li></ul>", "* 2019\\. A good year"),
            ("<blockquote># of users</blockquote>", "> \\# of users"),
        ],
    )
    def test_it_is_escaped_wherever_a_markdown_line_starts(self, html, markdown):
        assert Markdownify().convert(html) == markdown

    @pytest.mark.parametrize(
        ("html", "markdown"),
        [
            ("<p>In 2019. Then</p>", "In 2019. Then"),
            ("<p>-- a comment</p>", "-- a comment"),
            ("<p><b>Note</b> - read it</p>", "**Note** - read it"),
            ("<p><a href='/x'>Docs</a> - read them</p>", "[Docs](/x) - read them"),
            ("<p><span>One</span>- Two</p>", "One- Two"),
            ("<p>One<span></span>- Two</p>", "One- Two"),
            ("<h2>2019. A good year</h2>", "## 2019. A good year"),
            (
                "<table><tr><th>A</th></tr><tr><td>- none</td></tr></table>",
                "| A |\n| --- |\n| - none |",
            ),
            ("<pre># comment\n- item</pre>", "```\n# comment\n- item\n```"),
            ("<p><code># x</code></p>", "`# x`"),
        ],
    )
    def test_it_is_not_escaped_inside_a_line_or_in_code(self, html, markdown):
        assert Markdownify().convert(html) == markdown

    def test_a_code_block_is_fenced_with_its_declared_language(self):
        html = '<pre><code class="language-sql">SELECT 1;</code></pre>'

        assert Markdownify().convert(html) == "```sql\nSELECT 1;\n```"

    def test_a_code_block_without_language_has_a_bare_fence(self):
        assert Markdownify().convert("<pre>ls -l</pre>") == "```\nls -l\n```"

    def test_too_deep_a_document_is_a_conversion_error(self):
        depth = sys.getrecursionlimit()
        html = "<div>" * depth + "deep" + "</div>" * depth

        with pytest.raises(ConversionError, match="markdownify"):
            Markdownify().convert(html)

    def test_its_label_names_the_library_and_version(self):
        assert Markdownify().label == f"markdownify {version('markdownify')}"
