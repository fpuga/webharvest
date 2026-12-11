import json

import pytest

from bench.extractors.node import parse_output
from bench.model import Extraction, ExtractorError


pytestmark = pytest.mark.unit


class TestParseOutput:
    def test_reads_markdown_and_metadata(self):
        stdout = json.dumps({"markdown": "# T", "author": "Ada", "published": None})

        assert parse_output(stdout) == Extraction(
            markdown="# T", metadata={"author": "Ada", "date_published": ""}
        )

    @pytest.mark.parametrize(
        "stdout",
        ["", "not json", "[]", json.dumps({"author": None, "published": None})],
    )
    def test_unreadable_output_is_an_extractor_error(self, stdout):
        with pytest.raises(ExtractorError, match="unreadable output"):
            parse_output(stdout)
