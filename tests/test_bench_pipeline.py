from dataclasses import dataclass, replace

import pytest

from bench.extractors.pipeline import ExtractorSubject
from bench.model import ExtractorError, Page
from webharvest.convert import ConversionError
from webharvest.dom import Dom
from webharvest.extract import DEFAULT_EXTRACTOR


pytestmark = pytest.mark.unit

PAGE = Page("case", "https://example.com/post", "<main><p>Text</p></main>")


@dataclass(frozen=True)
class FailingConverter:
    """A ``Converter`` whose label and conversion both fail."""

    @property
    def label(self) -> str:
        raise ConversionError("tool not found: run bench/install.sh")

    def convert(self, html: str) -> str:  # noqa: ARG002  (the Converter signature)
        raise ConversionError("tool: exit 1: boom")


def drop_scripts(dom: Dom) -> None: ...


def trim(markdown: str) -> str:
    return markdown.strip()


class TestCommand:
    def test_names_every_stage_in_order(self, fake_converter):
        extractor = replace(
            DEFAULT_EXTRACTOR,
            prepass=(drop_scripts,),
            converter=fake_converter,
            postprocess=(trim,),
        )

        command = ExtractorSubject("x", extractor).command

        assert command == (
            f"webharvest: drop_scripts → {extractor.main_content!r}"
            f" → {extractor.converter!r} → trim"
        )


class TestErrors:
    def test_an_unreadable_converter_version_is_an_extractor_error(self):
        subject = ExtractorSubject(
            "x", replace(DEFAULT_EXTRACTOR, converter=FailingConverter())
        )

        with pytest.raises(ExtractorError, match="tool not found"):
            subject.version()

    def test_a_conversion_error_is_an_extractor_error(self):
        subject = ExtractorSubject(
            "x", replace(DEFAULT_EXTRACTOR, converter=FailingConverter())
        )

        with pytest.raises(ExtractorError, match=r"^tool: exit 1: boom$"):
            subject.extract(PAGE)
