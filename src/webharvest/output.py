"""The output directory: each page's Markdown and images, their slugs, and the manifest.

The layout is the output contract's (``webharvest help output``):
``DIR/manifest.json``, and per harvested page a flat ``DIR/<slug>.md`` with its
images in ``DIR/<slug>.images/``, in a ``DIR`` that was missing or empty.
``DirectoryImageSink`` is the ``ImageSink`` that saves them there.
"""

import re
from pathlib import Path
from urllib.parse import urlsplit

from webharvest.fetch import Fetcher, FetchError, Response, url_problem
from webharvest.frontmatter import Frontmatter
from webharvest.image_files import (
    ImageContent,
    check_image,
    decode_data_uri,
    image_file_name,
)
from webharvest.images import ImageDownloadError, ImageSource, image_source
from webharvest.manifest import Manifest, manifest_json


MANIFEST = "manifest.json"
PAGE_SUFFIX = ".md"
IMAGES_SUFFIX = ".images"
TEMPORARY_SUFFIX = ".tmp"
SLUG_MAX_CHARS = 100
"""Room for a readable host and path, far below a file system's 255-byte limit."""
NOT_IN_SLUG = re.compile(r"[^a-z0-9.]+")


class OutputDirError(Exception):
    """The output directory cannot be used or written; the message says why."""


class OutputDir:
    """The directory a harvest fills: created on construction, and refused if not empty.

    A missing or empty directory is the output contract's rule, so that the
    manifest describes every file in it.

    ``download_images`` says whether each page's web images are downloaded,
    through the fetcher that page names, or kept as links.
    """

    def __init__(self, path: Path, *, download_images: bool) -> None:
        self.path = path
        self._download_images = download_images
        self._slugs: set[str] = set()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except FileExistsError:
            # mkdir's exist_ok accepts only a directory: path is something else
            raise OutputDirError(f"{path} is not a directory") from None
        except OSError as error:
            raise OutputDirError(f"cannot create {path}: {error.strerror}") from None
        _refuse_unless_empty(path)

    @property
    def manifest_path(self) -> Path:
        return manifest_path(self.path)

    def page_files(self, url: str, *, downloader: Fetcher) -> PageFiles:
        """The files of the page named by ``url``, the URL its slug is taken from.

        Takes the slug of ``url``, unique in this harvest, so that the page's
        images and its Markdown share it. Its web images are downloaded through
        ``downloader`` when the directory downloads images.
        """
        name = self._unique_slug(url)
        images = DirectoryImageSink(
            self.path / f"{name}{IMAGES_SUFFIX}",
            downloader=downloader if self._download_images else None,
        )
        return PageFiles(self, name, images)

    def release(self, slug: str) -> None:
        """Free ``slug`` for another page of this harvest."""
        self._slugs.discard(slug)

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

    def __init__(self, out: OutputDir, slug: str, images: DirectoryImageSink) -> None:
        self.slug = slug
        self.images = images
        """Where the page's images are saved, as the pipeline localises them."""
        self._out = out

    def write(self, frontmatter: Frontmatter, markdown: str) -> str:
        """Write the page's Markdown file and return its name.

        ``markdown`` is written as given, after the frontmatter and a blank line.
        """
        name = self.slug + PAGE_SUFFIX
        text = f"{frontmatter.yaml_block()}\n{markdown}"
        _write(self._out.path / name, text.encode())
        return name

    def discard(self) -> None:
        """Remove the images saved for a page that will have no file, and free its slug."""
        self.images.remove_saved()
        self._out.release(self.slug)


class DirectoryImageSink:
    """An ``ImageSink`` that saves a page's images in its ``<slug>.images/`` folder.

    The output contract's policy (``webharvest help output``): a ``data:``
    image is always decoded, an ``http(s)`` one is downloaded through
    ``downloader`` only when there is one, anything else is kept as it is. A
    saved image is named by ``image_file_name``; the ``src`` returned is
    relative to the page's Markdown file. An image is saved, or fails, once per
    ``src``. The folder is created with the first image saved.
    """

    def __init__(self, directory: Path, *, downloader: Fetcher | None) -> None:
        self._directory = directory
        self._downloader = downloader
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
        source = image_source(src)
        if source is ImageSource.DATA:
            return self._save(index, src, decode_data_uri(src))
        if source is ImageSource.WEB and self._downloader:
            response = self._downloaded(src, self._downloader)
            return self._save(
                index, src, ImageContent(response.body, response.media_type)
            )
        return src

    @staticmethod
    def _downloaded(url: str, downloader: Fetcher) -> Response:
        if problem := url_problem(url):
            raise ImageDownloadError(f"invalid URL ({problem})")
        try:
            response = downloader.fetch(url)
        except FetchError as error:
            diagnostic = error.diagnostic
            raise ImageDownloadError(
                f"{diagnostic.code} ({diagnostic.detail})"
            ) from None
        check_image(response)
        return response

    def _save(self, index: int, src: str, image: ImageContent) -> str:
        name = image_file_name(index, src, image.media_type)
        try:
            self._directory.mkdir(exist_ok=True)
        except OSError as error:
            raise OutputDirError(
                f"cannot create {self._directory}: {error.strerror}"
            ) from None
        _write(self._directory / name, image.content)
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


def _refuse_unless_empty(path: Path) -> None:
    """Raise ``OutputDirError`` unless the directory ``path`` holds nothing."""
    try:
        holds_anything = any(path.iterdir())
    except OSError as error:
        raise OutputDirError(f"cannot read {path}: {error.strerror}") from None
    if holds_anything:
        raise OutputDirError(
            f"{path} is not empty: harvest into a new or empty directory"
        )
