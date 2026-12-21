"""webharvest's extraction pipeline and pre-pass as the bench measures them.

The ``scope-*`` configs are variants of webharvest's ``DEFAULT_EXTRACTOR``,
built with ``dataclasses.replace`` in ``bench/configs.py``, and every ``+pp``
config runs webharvest's ``PREPASS_STEPS``: the bench measures the package's
own stages, not copies of them (ticket 06, §11).
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace

from bench.model import (
    METADATA_FIELDS,
    Extraction,
    ExtractorError,
    Page,
    Subject,
    TakesPrepass,
)
from webharvest.convert import ConversionError
from webharvest.dom import parse, serialise
from webharvest.extract import Extractor
from webharvest.metadata import read_metadata
from webharvest.prepass import PREPASS_STEPS


@dataclass(frozen=True)
class KeepSources:
    """The bench's ``ImageSink``: every image keeps its ``src``, nothing is saved.

    The bench scores the Markdown against absolute image URLs (``images``
    assertions), and has no output directory to save into.
    """

    def localise(self, src: str, index: int) -> str:  # noqa: ARG002  (the ImageSink signature)
        return src


@dataclass(frozen=True)
class ExtractorSubject:
    """``parse`` the page and run ``extractor`` on it, with ``KeepSources``.

    The only place where webharvest's ``ConversionError`` becomes the bench's
    ``ExtractorError``. What the pipeline reports (the loss detector's
    ``no_content`` and ``suspected_loss``) is recorded as ``pipeline_diagnostics``.
    """

    name: str
    extractor: Extractor
    family: str = "boundary+converter"
    metadata: bool = False
    """Whether to report the metadata the pipeline read; else it scores ``n/a``."""

    @property
    def command(self) -> str:
        return f"webharvest: {stages(self.extractor, metadata=self.metadata)}"

    def with_prepass(self) -> Subject:
        """The steps become the pipeline's own pre-pass: the tree is parsed once."""
        return replace(self, extractor=replace(self.extractor, prepass=PREPASS_STEPS))

    def version(self) -> str:
        try:
            return self.extractor.converter.label
        except ConversionError as error:
            raise ExtractorError(str(error)) from error

    def extract(self, page: Page) -> Extraction:
        try:
            extraction = self.extractor.extract(
                parse(page.html, page.url), images=KeepSources()
            )
        except ConversionError as error:
            raise ExtractorError(str(error)) from error
        pipeline_diagnostics = tuple(
            f"{d.code}: {d.detail}" for d in extraction.diagnostics
        )
        if not self.metadata:
            return Extraction(
                markdown=extraction.markdown, pipeline_diagnostics=pipeline_diagnostics
            )
        metadata = extraction.metadata.written()
        return Extraction(
            markdown=extraction.markdown,
            metadata={field: metadata[field] or "" for field in METADATA_FIELDS},
            pipeline_diagnostics=pipeline_diagnostics,
        )


@dataclass(frozen=True)
class Prepassed:
    """``subject`` on the HTML after webharvest's pre-pass; named as ``subject``.

    Its ``command`` lists the pre-pass steps by name, as ``ExtractorSubject``'s
    does, then ``subject``'s command.
    """

    subject: Subject

    @property
    def name(self) -> str:
        return self.subject.name

    @property
    def family(self) -> str:
        return self.subject.family

    @property
    def command(self) -> str:
        steps = " → ".join(_step_names(PREPASS_STEPS))
        return f"webharvest pre-pass: {steps}; then {self.subject.command}"

    def version(self) -> str:
        return self.subject.version()

    def extract(self, page: Page) -> Extraction:
        return self.subject.extract(
            replace(page, html=prepass_html(page.html, page.url))
        )


def stages(extractor: Extractor, *, metadata: bool) -> str:
    """The stages in order: the steps by name, the other stages by their repr."""
    names = (
        *((read_metadata.__name__,) if metadata else ()),
        *_step_names(extractor.prepass),
        repr(extractor.main_content),
        repr(extractor.converter),
        *_step_names(extractor.postprocess),
        repr(extractor.loss),
    )
    return " → ".join(names)


def prepass_html(html: str, url: str) -> str:
    """Webharvest's pre-pass from HTML to HTML, for a subject that reads HTML."""
    dom = parse(html, url)
    for step in PREPASS_STEPS:
        step(dom)
    return serialise(dom)


def with_prepass(subject: Subject) -> Subject:
    """``subject`` with webharvest's pre-pass before it.

    Where a ``TakesPrepass`` subject places it; any other subject reads the
    pre-passed HTML.
    """
    if isinstance(subject, TakesPrepass):
        return subject.with_prepass()
    return Prepassed(subject)


def _step_names(steps: Iterable[Callable]) -> Iterator[str]:
    """Each step's name: a function's repr holds a memory address, its name is stable."""
    for step in steps:
        yield getattr(step, "__qualname__", repr(step))
