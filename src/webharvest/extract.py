"""The extraction pipeline: one parsed page in, its Markdown out (ADR 0001).

A pure pipeline of explicitly configured stages, so the bench can build
variants with ``dataclasses.replace(DEFAULT_EXTRACTOR, …)`` and measure them.
The order of the stages inside ``extract`` is load-bearing: they share one
mutable tree, which the metadata reader reads before the pre-pass changes it,
and whose body images are localised after the pre-pass made their ``src``
absolute and the main content was selected. Saving the images is the
``ImageSink``'s, which ``extract`` is given. Still to come: the loss detector,
on the final Markdown, which will own the ``no_content`` check (ticket 28).
"""

from collections.abc import Callable
from dataclasses import dataclass

from webharvest.convert import Converter, Markdownify
from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import Dom, serialise_elements
from webharvest.images import ImageSink, localise_images
from webharvest.main_content import DEFAULT_MAIN_CONTENT, MainContent
from webharvest.metadata import Metadata, read_metadata
from webharvest.prepass import PREPASS_STEPS, DomStep


MarkdownStep = Callable[[str], str]
"""A post-processing step: returns new Markdown."""


@dataclass(frozen=True)
class Extraction:
    """What the pipeline produced for one page."""

    markdown: str
    metadata: Metadata
    """What the page declares about itself, read from the untouched tree."""
    extractor: str
    """The stages used, for the frontmatter: ``main(main)+markdownify 1.2.4``.

    Informative, not stable: ``main(main)`` when the main content was the page's
    marked region, ``main(body)`` when it was the whole body.
    """
    diagnostics: tuple[Diagnostic, ...]
    """What the stages report about the content, in their order.

    ``image_download_failed`` when images could not be saved, ``no_content``
    when there is no Markdown.
    """


@dataclass(frozen=True)
class Extractor:
    prepass: tuple[DomStep, ...]
    main_content: MainContent
    converter: Converter
    """The only stage with a Protocol; it may raise ``ConversionError``."""
    postprocess: tuple[MarkdownStep, ...]

    def extract(self, dom: Dom, *, images: ImageSink) -> Extraction:
        """Run the stages on ``dom``, whose tree the pre-pass changes in place.

        ``images`` is asked about every image of the main content, in order.
        """
        metadata = read_metadata(dom, self.main_content)
        for dom_step in self.prepass:
            dom_step(dom)
        selection = self.main_content.select(dom)
        image_diagnostics = localise_images(selection.elements, images)
        markdown = self.converter.convert(serialise_elements(selection.elements))
        for markdown_step in self.postprocess:
            markdown = markdown_step(markdown)
        region = "main" if selection.marked else "body"
        return Extraction(
            markdown=markdown,
            metadata=metadata,
            extractor=f"main({region})+{self.converter.label}",
            diagnostics=(*image_diagnostics, *_no_content(markdown)),
        )


def _no_content(markdown: str) -> tuple[Diagnostic, ...]:
    if markdown.strip():
        return ()
    return (Diagnostic(Code.NO_CONTENT, "the main content gave no Markdown"),)


DEFAULT_EXTRACTOR = Extractor(
    prepass=PREPASS_STEPS,
    main_content=DEFAULT_MAIN_CONTENT,
    converter=Markdownify(),
    postprocess=(),
)
"""The pipeline ``harvest`` runs; nothing changes it (ticket 06, §10)."""
