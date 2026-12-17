"""The output directory: the files of each page with content, and the manifest.

The layout is the output contract's (ticket 04): ``DIR/manifest.json``, and per
harvested page a flat ``DIR/<slug>.md`` with its images in ``DIR/<slug>.images/``.
``DirectoryImageSink`` is the ``ImageSink`` that saves them there.
"""

import base64
import binascii
import mimetypes
import re
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, unquote_to_bytes, urlsplit

from webharvest.diagnostics import Code
from webharvest.fetch import Fetcher, FetchError, Response, url_problem
from webharvest.frontmatter import Frontmatter
from webharvest.gate import HTML_MEDIA_TYPES, gate
from webharvest.images import DATA_SCHEME, WEB_SCHEMES, ImageDownloadError
from webharvest.manifest import Manifest, manifest_json


MANIFEST = "manifest.json"
PAGE_SUFFIX = ".md"
IMAGES_SUFFIX = ".images"
TEMPORARY_SUFFIX = ".tmp"
SLUG_MAX_CHARS = 100
"""Room for a readable host and path, far below a file system's 255-byte limit."""
NOT_IN_SLUG = re.compile(r"[^a-z0-9.]+")
IMAGE_NAME_MAX_CHARS = 80
"""An image's basename, extension included, before its ``NN-`` prefix."""
EXTENSION_MAX_CHARS = 10
"""A longer "extension" is part of the name, and the media type's is added."""
NOT_IN_IMAGE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
DATA_IMAGE_STEM = "image"
"""The basename of an image with no name of its own: a ``data:`` URI, a path ``/``."""
DEFAULT_DATA_TYPE = "text/plain"
"""A ``data:`` URI's media type when it declares none (RFC 2397)."""
BASE64_QUANTUM = 4
MEDIA_TYPES = mimetypes.MimeTypes()
"""Python's own table of extensions, without the system's: the same names everywhere."""


class OutputDirError(Exception):
    """The output directory cannot be created or written; the message says which."""


class OutputDir:
    """The directory a harvest fills. Created on construction."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._slugs: set[str] = set()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise OutputDirError(f"cannot create {path}: {error.strerror}") from None

    @property
    def manifest_path(self) -> Path:
        return manifest_path(self.path)

    def page_files(
        self, url: str, *, fetcher: Fetcher, download_images: bool
    ) -> PageFiles:
        """The files of the page whose content came from ``url``, its final URL.

        Takes the slug of ``url``, unique in this harvest, so that the page's
        images and its Markdown share it. ``fetcher`` downloads the page's web
        images when ``download_images`` is set.
        """
        name = self._unique_slug(url)
        images = DirectoryImageSink(
            self.path / f"{name}{IMAGES_SUFFIX}",
            fetcher=fetcher,
            download=download_images,
        )
        return PageFiles(self.path, name, images, taken=self._slugs)

    def write_manifest(self, manifest: Manifest) -> None:
        """Replace ``manifest.json`` at once: a reader never sees half of it."""
        _write(self.manifest_path, manifest_json(manifest).encode())

    def _unique_slug(self, url: str) -> str:
        base = slug(url)
        candidate, number = base, 1
        while candidate in self._slugs:
            number += 1
            candidate = f"{base}-{number}"
        self._slugs.add(candidate)
        return candidate


class PageFiles:
    """The files of one page, named by one slug: ``<slug>.md`` and ``<slug>.images/``."""

    def __init__(
        self, directory: Path, slug: str, images: DirectoryImageSink, *, taken: set[str]
    ) -> None:
        self.slug = slug
        self.images = images
        """Where the page's images are saved, as the pipeline localises them."""
        self._directory = directory
        self._taken = taken

    def write(self, frontmatter: Frontmatter, markdown: str) -> str:
        """Write the page's Markdown file and return its name."""
        name = self.slug + PAGE_SUFFIX
        text = f"{frontmatter.yaml_block()}\n{markdown.strip()}\n"
        _write(self._directory / name, text.encode())
        return name

    def discard(self) -> None:
        """Remove the images saved for a page that will have no file, and free its slug."""
        self.images.remove_saved()
        self._taken.discard(self.slug)


class DirectoryImageSink:
    """An ``ImageSink`` that saves a page's images in its ``<slug>.images/`` folder.

    The output contract's policy (ticket 04): a ``data:`` image is always
    decoded, an ``http(s)`` one is downloaded through ``fetcher`` only with
    ``download``, anything else is kept as it is. A saved image is
    ``NN-<basename>``, ``NN`` its position in the page; the ``src`` returned is
    relative to the page's Markdown file. An image is saved, or fails, once per
    ``src``. The folder is created with the first image saved.
    """

    def __init__(self, directory: Path, *, fetcher: Fetcher, download: bool) -> None:
        self._directory = directory
        self._fetcher = fetcher
        self._download = download
        self._answers: dict[str, str | ImageDownloadError] = {}
        self._saved: list[Path] = []

    def localise(self, src: str, index: int) -> str:
        if src not in self._answers:
            try:
                self._answers[src] = self._localised(src, index)
            except ImageDownloadError as error:
                self._answers[src] = error
        answer = self._answers[src]
        if isinstance(answer, ImageDownloadError):
            raise answer
        return answer

    def remove_saved(self) -> None:
        """Remove the images this sink saved, and the folder if nothing else is in it."""
        for path in self._saved:
            path.unlink(missing_ok=True)
        self._saved.clear()
        if self._directory.is_dir() and not any(self._directory.iterdir()):
            self._directory.rmdir()

    def _localised(self, src: str, index: int) -> str:
        scheme = src[: src.find(":") + 1].lower()
        if scheme == DATA_SCHEME:
            content, media_type = _decode_data_uri(src)
            return self._save(index, DATA_IMAGE_STEM, media_type, content)
        if scheme in WEB_SCHEMES and self._download:
            response = self._downloaded(src)
            return self._save(index, _basename(src), response.media_type, response.body)
        return src

    def _downloaded(self, url: str) -> Response:
        if problem := url_problem(url):
            raise ImageDownloadError(f"invalid URL ({problem})")
        try:
            response = self._fetcher.fetch(url)
        except FetchError as error:
            diagnostic = error.diagnostic
            raise ImageDownloadError(
                f"{diagnostic.code} ({diagnostic.detail})"
            ) from None
        _check_image(response)
        return response

    def _save(self, index: int, basename: str, media_type: str, content: bytes) -> str:
        name = f"{index:02d}-{_with_extension(basename, media_type)}"
        try:
            self._directory.mkdir(exist_ok=True)
        except OSError as error:
            raise OutputDirError(
                f"cannot create {self._directory}: {error.strerror}"
            ) from None
        _write(self._directory / name, content)
        self._saved.append(self._directory / name)
        return f"{self._directory.name}/{name}"


def manifest_path(directory: Path) -> Path:
    """Where the manifest of a harvest into ``directory`` is."""
    return directory / MANIFEST


def slug(url: str) -> str:
    """A file name stem for ``url``: its host, path and query, readable.

    Lower case; every run of characters other than ``a-z``, ``0-9`` and ``.``
    becomes one ``-``; at most ``SLUG_MAX_CHARS``.
    """
    parts = urlsplit(url)
    text = f"{parts.hostname or ''}/{parts.path}?{parts.query}".lower()
    return NOT_IN_SLUG.sub("-", text)[:SLUG_MAX_CHARS].strip("-.") or "page"


def _check_image(response: Response) -> None:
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


def _decode_data_uri(src: str) -> tuple[bytes, str]:
    """The bytes and media type of a ``data:`` URI, decoded as a browser does.

    RFC 2397, with the WHATWG's forgiving base64: whitespace is ignored and the
    padding may be missing.
    """
    header, comma, payload = src[len(DATA_SCHEME) :].partition(",")
    if not comma:
        raise ImageDownloadError("a data: URI without a comma")
    parameters = [parameter.strip().lower() for parameter in header.split(";")]
    media_type = parameters[0] or DEFAULT_DATA_TYPE
    content = unquote_to_bytes(payload)
    if parameters[-1] != "base64":
        return content, media_type
    encoded = re.sub(rb"\s", b"", content).rstrip(b"=")
    if len(encoded) % BASE64_QUANTUM == 1:
        raise ImageDownloadError("invalid base64 in a data: URI")
    encoded += b"=" * (-len(encoded) % BASE64_QUANTUM)
    try:
        return base64.b64decode(encoded, validate=True), media_type
    except binascii.Error:
        raise ImageDownloadError("invalid base64 in a data: URI") from None


def _basename(url: str) -> str:
    """The last segment of ``url``'s path, decoded, or ``DATA_IMAGE_STEM`` without one."""
    return unquote(PurePosixPath(urlsplit(url).path).name) or DATA_IMAGE_STEM


def _with_extension(basename: str, media_type: str) -> str:
    """``basename`` safe as a file name, with the extension of ``media_type`` if it has none.

    Every run of characters other than ``A-Z``, ``a-z``, ``0-9``, ``.``, ``_``
    and ``-`` becomes one ``-``, and the stem is cut so that the name has at
    most ``IMAGE_NAME_MAX_CHARS``.
    """
    safe = NOT_IN_IMAGE_NAME.sub("-", basename).strip("-.")
    suffix = PurePosixPath(safe).suffix if safe else ""
    if len(suffix) > EXTENSION_MAX_CHARS:
        suffix = ""
    stem = safe.removesuffix(suffix).strip("-.") or DATA_IMAGE_STEM
    if not suffix:
        suffix = MEDIA_TYPES.guess_extension(media_type) or ""
    return stem[: IMAGE_NAME_MAX_CHARS - len(suffix)] + suffix


def _write(target: Path, content: bytes) -> None:
    """Write a temporary file beside ``target``, then rename it over ``target``.

    Opened as any file, so it gets the permissions of the umask; removed if
    the write fails or is interrupted.
    """
    temporary = target.with_name(f".{target.name}{TEMPORARY_SUFFIX}")
    try:
        temporary.write_bytes(content)
        temporary.replace(target)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise OutputDirError(f"cannot write {target}: {error.strerror}") from None
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
