"""Derived rows: one tool for the body, another for the metadata.

``BodyPlusMetadata`` is research 02's row: author and published date from
trafilatura's metadata extractor, modified date from
``htmldate.find_date(original_date=False)``. ``BodyPlusDeclaredMetadata`` is
ticket 06's: every field from what the page declares (``bench/metadata.py``).
"""

from dataclasses import dataclass
from importlib.metadata import version

import htmldate
import trafilatura

from bench.metadata import read_metadata
from bench.model import Extraction, ExtractorError, Page, Subject


@dataclass(frozen=True)
class BodyPlusMetadata:
    body: Subject
    family: str = "derived"

    @property
    def name(self) -> str:
        return f"{self.body.name}+meta"

    @property
    def command(self) -> str:
        return (
            f"body: {self.body.name}; author, date_published: "
            "trafilatura.extract_metadata; date_modified: "
            "htmldate.find_date(original_date=False)"
        )

    def version(self) -> str:
        return (
            f"{self.body.version()}; trafilatura {version('trafilatura')}, "
            f"htmldate {version('htmldate')}"
        )

    def extract(self, page: Page) -> Extraction:
        body = self.body.extract(page)
        try:
            document = trafilatura.extract_metadata(page.html, default_url=page.url)
            modified = htmldate.find_date(page.html, original_date=False, url=page.url)
        except (ValueError, TypeError) as error:
            raise ExtractorError(
                f"metadata: {type(error).__name__}: {error}"
            ) from error
        metadata = {
            "author": document.author or "",
            "date_published": document.date or "",
            "date_modified": modified or "",
        }
        return Extraction(markdown=body.markdown, metadata=metadata)


@dataclass(frozen=True)
class BodyPlusDeclaredMetadata:
    """The body of ``body``, the metadata of ``bench/metadata.py``.

    It reads the HTML the runner gives, pre-passed in a ``+pp`` config; the
    pre-pass leaves JSON-LD, ``<meta>`` and ``<time>`` as they are, and a link
    made absolute keeps its path, so the result is the one on the original HTML.
    """

    body: Subject
    family: str = "derived"

    @property
    def name(self) -> str:
        return f"{self.body.name}+meta"

    @property
    def command(self) -> str:
        return (
            f"body: {self.body.name}; author, date_published, date_modified: "
            "bench/metadata.py (JSON-LD article, then <meta>, then byline/<time> in scope)"
        )

    def version(self) -> str:
        return self.body.version()

    def extract(self, page: Page) -> Extraction:
        body = self.body.extract(page)
        return Extraction(
            markdown=body.markdown, metadata=read_metadata(page.html, page.url)
        )
