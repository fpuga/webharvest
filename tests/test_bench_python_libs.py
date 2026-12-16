import json

import pytest

from bench.extractors.python_libs import parse_job_output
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
