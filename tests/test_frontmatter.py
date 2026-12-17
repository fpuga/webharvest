import dataclasses
from datetime import UTC, datetime, timedelta, timezone

import pytest
import yaml

from webharvest.diagnostics import Code, Diagnostic
from webharvest.frontmatter import Frontmatter
from webharvest.manifest import Origin, Outcome, PageRecord
from webharvest.metadata import Metadata


pytestmark = pytest.mark.unit

URL = "https://example.com/post"
PAGE = PageRecord(
    url=URL,
    final_url=URL,
    origin=Origin.REQUESTED,
    outcome=Outcome.HARVESTED,
    http_status=200,
    file=None,
    diagnostics=(),
)
FRONTMATTER = Frontmatter(
    page=PAGE,
    fetched_at=datetime(2026, 12, 16, 9, 30, 5, 123, tzinfo=UTC),
    metadata=Metadata(),
    extractor="main(main)+markdownify 1.2.4",
    webharvest_version="0.1.0",
)


def fields_of(frontmatter: Frontmatter) -> dict:
    block = frontmatter.yaml_block().removeprefix("---\n").removesuffix("---\n")
    return yaml.safe_load(block)


class TestYamlBlock:
    def test_fields_are_in_the_contracts_order_and_missing_ones_omitted(self):
        diagnostics = (
            Diagnostic(Code.SUSPECTED_LOSS, "a list is missing"),
            Diagnostic(Code.RENDERED, "aria-busy"),
        )
        page = dataclasses.replace(PAGE, diagnostics=diagnostics)
        frontmatter = dataclasses.replace(
            FRONTMATTER, page=page, metadata=Metadata(title="Post")
        )

        assert frontmatter.yaml_block() == (
            "---\n"
            'url: "https://example.com/post"\n'
            'final_url: "https://example.com/post"\n'
            "http_status: 200\n"
            'fetched_at: "2026-12-16T09:30:05Z"\n'
            'title: "Post"\n'
            'extractor: "main(main)+markdownify 1.2.4"\n'
            'diagnostics: ["suspected_loss", "rendered"]\n'
            'webharvest_version: "0.1.0"\n'
            "---\n"
        )

    def test_every_metadata_field_found_is_written(self):
        metadata = {
            "title": 'Q&A: "quotes", #hash, café',
            "author": "Ada: Lovelace",
            "date_published": "2026-01-02",
            "date_modified": "2026-01-03T10:00:00+01:00",
            "language": "en",
        }

        fields = fields_of(
            dataclasses.replace(FRONTMATTER, metadata=Metadata(**metadata))
        )

        assert {name: fields[name] for name in metadata} == metadata

    def test_fetched_at_is_written_in_utc(self):
        madrid = datetime(2026, 12, 16, 10, 30, tzinfo=timezone(timedelta(hours=1)))

        fields = fields_of(dataclasses.replace(FRONTMATTER, fetched_at=madrid))

        assert fields["fetched_at"] == "2026-12-16T09:30:00Z"
