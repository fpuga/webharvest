"""Body images: each image of the main content pointed at the file saved for it.

The ``ImageSink`` port decides what happens to one image and where it goes
(ADR 0001); ``localise_images`` is the pipeline stage that asks it about every
``<img>`` of the main content, after the pre-pass made their ``src`` absolute
and before the converter writes them as ``![alt](src "title")`` (ticket 06,
§3 step 5). Working on the tree keeps base64 blobs out of the Markdown.
"""

from collections import Counter
from collections.abc import Iterable
from enum import Enum
from typing import Protocol

from lxml import html as lxml_html

from webharvest.diagnostics import Code, Diagnostic


WEB_SCHEMES = frozenset({"http", "https"})


class ImageSource(Enum):
    """Where an image's bytes are, by the scheme of its ``src``."""

    DATA = "data"
    """Inline in the page: saved without a title, its URL being its content."""
    WEB = "web"
    """On the web, ``http(s)``: when saved, it is titled with its URL."""
    OTHER = "other"
    """Empty, relative or another scheme: kept as it is."""


def image_source(src: str) -> ImageSource:
    """Where the image ``src`` is; schemes in any case, as browsers read them."""
    scheme, colon, _ = src.partition(":")
    if not colon:
        return ImageSource.OTHER
    if scheme.lower() == ImageSource.DATA.value:
        return ImageSource.DATA
    if scheme.lower() in WEB_SCHEMES:
        return ImageSource.WEB
    return ImageSource.OTHER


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
    that failed keeps its ``src``, except a ``data:`` one, which keeps only its
    header (``data:image/png;base64,``) so that its blob stays out of the
    Markdown. The failures are one ``image_download_failed`` that counts the
    images (by ``src``) per reason.
    """
    failures: dict[str, str] = {}
    images = (image for element in elements for image in element.iter("img"))
    for index, image in enumerate(images, start=1):
        src = image.get("src", "")
        source = image_source(src)
        try:
            local = sink.localise(src, index)
        except ImageDownloadError as error:
            failures[src] = str(error)
            if source is ImageSource.DATA:
                image.set("src", _without_payload(src))
            continue
        if local == src:
            continue
        image.set("src", local)
        if source is ImageSource.WEB:
            image.set("title", src)
    return _failed(failures)


def _without_payload(data_uri: str) -> str:
    """The header of ``data_uri`` up to its comma, or all of it without one."""
    header, comma, _ = data_uri.partition(",")
    return header + comma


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
