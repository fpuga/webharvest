"""Derived rows: one tool for the body, another for the metadata.

``BodyPlusMetadata`` is research 02's row: author and published date from
trafilatura's metadata extractor, modified date from
``htmldate.find_date(original_date=False)``. webharvest's own metadata reader
is measured through ``ExtractorSubject(…, metadata=True)`` instead.
"""

from dataclasses import dataclass, replace
from importlib.metadata import version

import htmldate
import trafilatura

from bench.extractors.pipeline import with_prepass
from bench.model import Extraction, ExtractorError, Page, Subject


@dataclass(frozen=True)
class BodyPlusMetadata:
    """The body of ``body``; the metadata of trafilatura and htmldate.

    The metadata is read from the page's HTML as the runner gives it.
    """

    body: Subject
    family: str = "derived"

    @property
    def name(self) -> str:
        return f"{self.body.name}+meta"

    @property
    def command(self) -> str:
        return (
            f"body: {self.body.command}; author, date_published: "
            "trafilatura.extract_metadata; date_modified: "
            "htmldate.find_date(original_date=False)"
        )

    def with_prepass(self) -> Subject:
        """The pre-pass on the body only, so the metadata is read from the original page."""
        return replace(self, body=with_prepass(self.body))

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
