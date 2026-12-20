"""Image files: what a body image is saved as, its bytes and its file's name.

The output contract's rules (``webharvest help output``): a ``data:`` URI is
decoded as a browser decodes it, a download is checked to hold an image, and
the file is ``NN-<basename>`` with its media type's extension. Pure:
``DirectoryImageSink`` in ``output.py`` writes what these rules decide.
"""

import base64
import binascii
import mimetypes
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import unquote, unquote_to_bytes, urlsplit

from webharvest.diagnostics import Code
from webharvest.fetch import Response
from webharvest.gate import gate
from webharvest.images import ImageDownloadError, ImageSource, image_source
from webharvest.media_type import HTML_MEDIA_TYPES


IMAGE_NAME_MAX_CHARS = 80
"""An image's basename, extension included, before its ``NN-`` prefix."""
EXTENSION_MAX_CHARS = 10
"""A longer "extension" is part of the name, and the media type's is added."""
NOT_IN_IMAGE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
IMAGE_STEM = "image"
"""The basename of an image with no name of its own: a ``data:`` URI, a path ``/``."""
DEFAULT_DATA_TYPE = "text/plain"
"""A ``data:`` URI's media type when it declares none (RFC 2397)."""
BASE64_QUANTUM = 4
MEDIA_TYPES = mimetypes.MimeTypes()
"""Python's own table of extensions, without the system's: the same names everywhere."""
UNLISTED_EXTENSIONS = {
    "image/apng": ".apng",
    "image/jpg": ".jpg",
    "image/jxl": ".jxl",
    "image/pjpeg": ".jpg",
    "image/x-icon": ".ico",
    "image/x-ms-bmp": ".bmp",
    "image/x-png": ".png",
}
"""Image types in use that Python's table lacks (checked on Python 3.14.2)."""


@dataclass(frozen=True)
class ImageContent:
    """An image's bytes and the media type they were given as."""

    content: bytes
    media_type: str


def decode_data_uri(src: str) -> ImageContent:
    """The bytes and media type of a ``data:`` URI, decoded as a browser does.

    RFC 2397, with the WHATWG's forgiving base64: whitespace is ignored and the
    padding may be missing. Raises ``ImageDownloadError`` when it cannot be
    decoded.
    """
    header, comma, payload = src.partition(":")[2].partition(",")
    if not comma:
        raise ImageDownloadError("a data: URI without a comma")
    parameters = [parameter.strip().lower() for parameter in header.split(";")]
    media_type = parameters[0] or DEFAULT_DATA_TYPE
    content = unquote_to_bytes(payload)
    if parameters[-1] != "base64":
        return ImageContent(content, media_type)
    encoded = re.sub(rb"\s", b"", content).rstrip(b"=")
    if len(encoded) % BASE64_QUANTUM == 1:
        raise ImageDownloadError("invalid base64 in a data: URI")
    encoded += b"=" * (-len(encoded) % BASE64_QUANTUM)
    try:
        return ImageContent(base64.b64decode(encoded, validate=True), media_type)
    except binascii.Error:
        raise ImageDownloadError("invalid base64 in a data: URI") from None


def check_image(response: Response) -> None:
    """Raise ``ImageDownloadError`` unless ``response`` holds the image.

    The gate's rules for a challenge and an error status; a response of another
    type passes, except HTML, which is a page (a login, an error) in its place.
    """
    for diagnostic in gate(response):
        if diagnostic.code is Code.HTTP_ERROR:
            raise ImageDownloadError(f"HTTP {response.status} ({diagnostic.detail})")
        if diagnostic.code is Code.CHALLENGE:
            raise ImageDownloadError(f"challenge ({diagnostic.detail})")
    if response.media_type in HTML_MEDIA_TYPES:
        raise ImageDownloadError(f"{response.media_type}, not an image")


def image_file_name(index: int, src: str, media_type: str) -> str:
    """``NN-<basename>`` for the ``index``-th image of a page, saved from ``src``.

    ``NN`` is ``index`` with at least two digits. The basename is the last
    segment of ``src``'s path, decoded, or ``IMAGE_STEM`` without one (always
    for a ``data:`` URI). Every run of characters other than ``A-Z``, ``a-z``,
    ``0-9``, ``.``, ``_`` and ``-`` becomes one ``-``; the extension of
    ``media_type`` is added when the name has none; the stem is cut so that the
    basename has at most ``IMAGE_NAME_MAX_CHARS``.
    """
    return f"{index:02d}-{_with_extension(_basename(src), media_type)}"


def _basename(src: str) -> str:
    if image_source(src) is ImageSource.DATA:
        return IMAGE_STEM
    return unquote(PurePosixPath(urlsplit(src).path).name) or IMAGE_STEM


def _with_extension(basename: str, media_type: str) -> str:
    safe = NOT_IN_IMAGE_NAME.sub("-", basename).strip("-.")
    suffix = PurePosixPath(safe).suffix if safe else ""
    if len(suffix) > EXTENSION_MAX_CHARS:
        suffix = ""
    stem = safe.removesuffix(suffix).strip("-.") or IMAGE_STEM
    if not suffix:
        suffix = _extension_of(media_type)
    return stem[: IMAGE_NAME_MAX_CHARS - len(suffix)] + suffix


def _extension_of(media_type: str) -> str:
    """The extension of ``media_type``, or none when it is unknown."""
    return (
        UNLISTED_EXTENSIONS.get(media_type)
        or MEDIA_TYPES.guess_extension(media_type)
        or ""
    )
