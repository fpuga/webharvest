"""Body images: each image of the main content pointed at the file saved for it.

The ``ImageSink`` port decides what happens to one image and where it goes
(ADR 0001); ``localise_images`` is the pipeline stage that asks it about every
``<img>`` of the main content, after the pre-pass made their ``src`` absolute
and before the converter writes them as ``![alt](src "title")`` (ticket 06,
§3 step 5). Working on the tree keeps base64 blobs out of the Markdown.
"""

from collections import Counter
from collections.abc import Iterable
from typing import Protocol

from lxml import html as lxml_html

from webharvest.diagnostics import Code, Diagnostic


DATA_SCHEME = "data:"
"""An image inline in the page: saved without a title, its URL being its content."""
WEB_SCHEMES = ("http:", "https:")
"""An image on the web: when saved, it is titled with its URL."""


class ImageDownloadError(Exception):
    """One image could not be saved; the message is the reason, for the diagnostic."""


class ImageSink(Protocol):
    def localise(self, src: str, index: int) -> str:
        """The ``src`` to write for the image ``src``, the ``index``-th of its page.

        Total: any value of ``src`` is answered, the image's own ``src`` when it
        is not saved. Raise ``ImageDownloadError`` when saving it failed.
        """
        ...


def localise_images(
    elements: Iterable[lxml_html.HtmlElement], sink: ImageSink
) -> tuple[Diagnostic, ...]:
    """Ask ``sink`` about every ``<img>`` in ``elements``, in document order, from 1.

    An image saved from the web gets its original URL as ``title``. An image
    that failed keeps its ``src``; the failures are one ``image_download_failed``
    that counts the images (by ``src``) per reason.
    """
    failures: dict[str, str] = {}
    images = (image for element in elements for image in element.iter("img"))
    for index, image in enumerate(images, start=1):
        src = image.get("src", "")
        try:
            local = sink.localise(src, index)
        except ImageDownloadError as error:
            failures[src] = str(error)
            continue
        if local == src:
            continue
        image.set("src", local)
        if src.lower().startswith(WEB_SCHEMES):
            image.set("title", src)
    return _failed(failures)


def _failed(failures: dict[str, str]) -> tuple[Diagnostic, ...]:
    if not failures:
        return ()
    reasons = Counter(failures.values())
    images = "1 image" if len(failures) == 1 else f"{len(failures)} images"
    if len(reasons) == 1:
        detail = f"{images} not saved: {next(iter(reasons))}"
    else:
        counted = "; ".join(
            f"{count} for {reason}" for reason, count in reasons.items()
        )
        detail = f"{images} not saved: {counted}"
    return (Diagnostic(Code.IMAGE_DOWNLOAD_FAILED, detail),)
