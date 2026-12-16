"""webharvest's extraction pipeline as a bench subject.

The ``scope-*`` configs are variants of webharvest's ``DEFAULT_EXTRACTOR``,
built with ``dataclasses.replace`` in ``bench/configs.py``: the bench measures
the package's own stages, not copies of them (ticket 06, §11).
"""

from collections.abc import Callable
from dataclasses import dataclass

from bench.model import Extraction, ExtractorError, Page
from webharvest.convert import ConversionError
from webharvest.dom import parse
from webharvest.extract import Extractor


@dataclass(frozen=True)
class ExtractorSubject:
    """``parse`` the page and run ``extractor`` on it.

    The only place where webharvest's ``ConversionError`` becomes the bench's
    ``ExtractorError``.
    """

    name: str
    extractor: Extractor
    family: str = "boundary+converter"

    @property
    def command(self) -> str:
        """The stages in order: the steps by name, the other stages by their repr.

        A step is a function, whose repr holds a memory address; its name is stable.
        """
        stages = (
            *(_step_name(step) for step in self.extractor.prepass),
            repr(self.extractor.main_content),
            repr(self.extractor.converter),
            *(_step_name(step) for step in self.extractor.postprocess),
        )
        return f"webharvest: {' → '.join(stages)}"

    def version(self) -> str:
        try:
            return self.extractor.converter.label
        except ConversionError as error:
            raise ExtractorError(str(error)) from error

    def extract(self, page: Page) -> Extraction:
        try:
            extraction = self.extractor.extract(parse(page.html, page.url))
        except ConversionError as error:
            raise ExtractorError(str(error)) from error
        return Extraction(markdown=extraction.markdown)


def _step_name(step: Callable) -> str:
    return getattr(step, "__qualname__", repr(step))
