"""Python extractors: trafilatura, readability-lxml → xberg, markitdown.

The versions in the ``bench`` dependency group run in-process. Another
trafilatura version runs ``trafilatura_job.py`` in an isolated uv environment.
"""

import io
import json
import sys
import warnings
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path

from bench.extractors import trafilatura_job
from bench.extractors._frontmatter import split_frontmatter
from bench.extractors._subprocess import run_tool
from bench.model import Extraction, ExtractorError, Page


with warnings.catch_warnings():
    # urllib3 (via markitdown's requests) warns about optional SOCKS support on import.
    warnings.simplefilter("ignore")
    import html_to_markdown
    from markitdown import MarkItDown, StreamInfo
    from readability import Document


JOB_SCRIPT = Path(trafilatura_job.__file__)
HARVEST_WEB_FLAGS = {"formatting": True, "links": True}
"""``harvest_web.py`` runs ``trafilatura --markdown --formatting --links --with-metadata``."""


@contextmanager
def _library_errors(tool: str) -> Generator[None]:
    """A third-party library that crashes is a result to record, not a bench bug."""
    try:
        yield
    except Exception as error:
        message = f"{tool}: {type(error).__name__}: {str(error)[:200]}"
        raise ExtractorError(message) from error


def _trafilatura_extraction(markdown: str) -> Extraction:
    fields, body = split_frontmatter(markdown)
    metadata = {
        "author": fields.get("author", ""),
        "date_published": fields.get("date", ""),
    }
    return Extraction(markdown=body, metadata=metadata)


@dataclass(frozen=True)
class Trafilatura:
    """trafilatura with CLI-equivalent flags, in-process or at a pinned version."""

    name: str
    options: dict[str, bool]
    pinned: str | None = None
    """Run this version in an isolated uv environment instead of in-process."""
    family: str = "main-content"

    @property
    def command(self) -> str:
        flags = " ".join(f"--{flag}" for flag, on in sorted(self.options.items()) if on)
        return f"trafilatura --markdown --with-metadata {flags} (extract(url=final_url))".replace(
            "  ", " "
        )

    def version(self) -> str:
        return self.pinned or version("trafilatura")

    def extract(self, page: Page) -> Extraction:
        if self.pinned is None:
            with _library_errors("trafilatura"):
                markdown = trafilatura_job.extract_markdown(
                    page.html, page.url, self.options
                )
            return _trafilatura_extraction(markdown)
        command = [
            "uv", "run", "--no-project", "--isolated", "--quiet",
            "--python", sys.executable,
            "--with", f"trafilatura=={self.pinned}",
            "python", "-I", "-W", "ignore", JOB_SCRIPT,
        ]  # fmt: skip
        job = json.dumps({"html": page.html, "url": page.url, "options": self.options})
        output = json.loads(run_tool(command, job))
        if output["version"] != self.pinned:
            raise ExtractorError(
                f"ran trafilatura {output['version']}, want {self.pinned}"
            )
        return _trafilatura_extraction(output["markdown"])


@dataclass(frozen=True)
class ReadabilityXberg:
    """readability-lxml picks the article; xberg html-to-markdown converts it."""

    name: str = "readability-lxml-xberg"
    family: str = "boundary+converter"
    command: str = "readability.Document(html, url).summary(html_partial=True) → html_to_markdown.convert(base_url)"

    def version(self) -> str:
        return f"readability-lxml {version('readability-lxml')}, html-to-markdown {version('html-to-markdown')}"

    def extract(self, page: Page) -> Extraction:
        options = html_to_markdown.ConversionOptions(
            extract_metadata=False, base_url=page.url
        )
        with _library_errors("readability-lxml/xberg"):
            document = Document(page.html, url=page.url)
            article = document.summary(html_partial=True)
            markdown = html_to_markdown.convert(article, options).content or ""
            author = document.author() or ""
        return Extraction(markdown=markdown, metadata={"author": author})


@dataclass(frozen=True)
class MarkItDownFullPage:
    """markitdown on the whole page: harvest_web.py's fallback, the recall reference."""

    name: str = "markitdown"
    family: str = "full-page"
    command: str = "markitdown (convert_stream, .html)"
    _converter: MarkItDown = field(
        default_factory=MarkItDown, repr=False, compare=False
    )

    def version(self) -> str:
        return version("markitdown")

    def extract(self, page: Page) -> Extraction:
        info = StreamInfo(
            extension=".html", mimetype="text/html", charset="utf-8", url=page.url
        )
        with _library_errors("markitdown"):
            result = self._converter.convert_stream(
                io.BytesIO(page.html.encode()), stream_info=info
            )
        return Extraction(markdown=result.markdown or "")
