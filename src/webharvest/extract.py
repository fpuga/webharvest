"""The extraction pipeline: one parsed page in, its Markdown out, and its default.

A pure pipeline of explicitly configured stages, so the bench can build
variants with ``dataclasses.replace(DEFAULT_EXTRACTOR, …)`` and measure them.
The order of the stages inside ``extract`` is load-bearing: they share one
mutable tree, which the metadata reader reads before the pre-pass changes it,
and whose body images are localised after the pre-pass made their ``src``
absolute and the main content was selected. Saving the images is the
``ImageSink``'s, which ``extract`` is given. The loss detector comes last: it
compares the converter's input with the final Markdown, after post-processing.
"""

from collections.abc import Callable
from dataclasses import dataclass

from webharvest.convert import Converter, Markdownify
from webharvest.diagnostics import Diagnostic
from webharvest.dom import Dom, serialise_elements
from webharvest.images import ImageSink, localise_images
from webharvest.loss import DEFAULT_LOSS_DETECTOR, LossDetector
from webharvest.main_content import DEFAULT_MAIN_CONTENT, MainContent
from webharvest.metadata import Metadata, read_metadata
from webharvest.prepass import PREPASS_STEPS, DomStep


MarkdownStep = Callable[[str], str]
"""A post-processing step: returns new Markdown."""


def trim_whitespace(markdown: str) -> str:
    """``markdown`` without the blank lines and spaces around it, ending with one newline.

    The converter's whitespace around the content is not the page's. Markdown
    that is only whitespace becomes ``""``.
    """
    trimmed = markdown.strip()
    return f"{trimmed}\n" if trimmed else ""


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

    ``image_download_failed`` when images could not be saved, then the loss
    detector's: ``no_content`` when there is no Markdown, ``suspected_loss``
    when the Markdown may miss content of the main content.
    """


@dataclass(frozen=True)
class Extractor:
    prepass: tuple[DomStep, ...]
    main_content: MainContent
    converter: Converter
    """The only stage with a Protocol; it may raise ``ConversionError``."""
    postprocess: tuple[MarkdownStep, ...]
    loss: LossDetector

    def extract(self, dom: Dom, *, images: ImageSink) -> Extraction:
        """Run the stages on ``dom``, whose tree the pre-pass changes in place.

        ``images`` is asked about every image of the main content, in order.
        """
        metadata = read_metadata(dom, self.main_content)
        for dom_step in self.prepass:
            dom_step(dom)
        selection = self.main_content.select(dom)
        image_diagnostics = localise_images(selection.elements, images)
        html = serialise_elements(selection.elements)
        markdown = self.converter.convert(html)
        for markdown_step in self.postprocess:
            markdown = markdown_step(markdown)
        region = "main" if selection.marked else "body"
        return Extraction(
            markdown=markdown,
            metadata=metadata,
            extractor=f"main({region})+{self.converter.label}",
            diagnostics=(*image_diagnostics, *self.loss.check(html, markdown)),
        )


DEFAULT_EXTRACTOR = Extractor(
    prepass=PREPASS_STEPS,
    main_content=DEFAULT_MAIN_CONTENT,
    converter=Markdownify(),
    postprocess=(trim_whitespace,),
    loss=DEFAULT_LOSS_DETECTOR,
)
"""The pipeline ``harvest`` runs; no flag or environment variable changes it."""
