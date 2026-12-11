"""The derived row of research 02: one tool for the body, others for the metadata.

Body from the best boundary+converter config, author and published date from
trafilatura's metadata extractor, modified date from
``htmldate.find_date(original_date=False)``: the probable shape of the
ticket 06 strategy.
"""

from dataclasses import dataclass
from importlib.metadata import version

import htmldate
import trafilatura

from bench.model import Extraction, Extractor, ExtractorError, Page


@dataclass(frozen=True)
class BodyPlusMetadata:
    body: Extractor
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
