import json

import pytest
from bs4 import BeautifulSoup

from bench.extractors.python_libs import code_language, parse_job_output
from bench.model import Extraction, ExtractorError


pytestmark = pytest.mark.unit


class TestParseJobOutput:
    def test_reads_the_frontmatter_and_body(self):
        markdown = "---\nauthor: Ada\ndate: 2025-01-10\n---\n# T\n"
        stdout = json.dumps({"markdown": markdown, "version": "2.3.1"})

        assert parse_job_output(stdout, "2.3.1") == Extraction(
            markdown="# T\n", metadata={"author": "Ada", "date_published": "2025-01-10"}
        )

    def test_another_version_is_an_extractor_error(self):
        stdout = json.dumps({"markdown": "", "version": "2.4.0"})

        with pytest.raises(
            ExtractorError, match=r"ran trafilatura 2\.4\.0, want 2\.3\.1"
        ):
            parse_job_output(stdout, "2.3.1")

    @pytest.mark.parametrize(
        "stdout", ["", "Traceback", "[]", json.dumps({"version": "2.3.1"})]
    )
    def test_unreadable_output_is_an_extractor_error(self, stdout):
        with pytest.raises(ExtractorError, match="unreadable output"):
            parse_job_output(stdout, "2.3.1")


def _pre(html: str):
    return BeautifulSoup(html, "html.parser").find("pre")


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
