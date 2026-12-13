"""Python extractors: trafilatura, readability-lxml → xberg, markitdown, and the scope converters.

The versions in the ``bench`` dependency group run in-process. Another
trafilatura version runs ``trafilatura_job.py`` in an isolated uv environment.
"""

import io
import json
import re
import sys
import warnings
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path

from bench.extractors._frontmatter import split_frontmatter
from bench.extractors._subprocess import read_json_object, run_tool
from bench.model import Extraction, ExtractorError, Page
from bench.scope import DESCRIPTION, scope


with warnings.catch_warnings():
    # urllib3 (via trafilatura, and markitdown's requests) warns about optional
    # SOCKS support on import.
    warnings.simplefilter("ignore")
    import html_to_markdown
    import markdownify
    from bs4 import BeautifulSoup, Tag
    from markitdown import MarkItDown, MarkItDownException, StreamInfo
    from readability import Document
    from readability.readability import Unparseable

    from bench.extractors import trafilatura_job


JOB_SCRIPT = Path(trafilatura_job.__file__)
UV_CACHE_MISS = "the network was disabled"
"""In uv's error when ``--offline`` needs a package that is not in its cache."""
HARVEST_WEB_FLAGS = {"formatting": True, "links": True}
"""``harvest_web.py`` runs ``trafilatura --markdown --formatting --links --with-metadata``."""


@contextmanager
def _library_errors(tool: str, *errors: type[Exception]) -> Generator[None]:
    """A library's own errors are a result to record; anything else is a bench bug."""
    try:
        yield
    except errors as error:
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
            # trafilatura reports a failed extraction by returning nothing.
            markdown = trafilatura_job.extract_markdown(
                page.html, page.url, self.options
            )
            return _trafilatura_extraction(markdown)
        job = json.dumps({"html": page.html, "url": page.url, "options": self.options})
        command = [
            *self._uv_run(offline=True),
            "python",
            "-I",
            "-W",
            "ignore",
            JOB_SCRIPT,
        ]
        try:
            stdout = run_tool(command, job)
        except ExtractorError as error:
            if UV_CACHE_MISS in str(error):
                message = f"trafilatura=={self.pinned} is not in uv's cache: run bench/install.sh"
                raise ExtractorError(message) from None
            raise
        return parse_job_output(stdout, self.pinned)

    def install(self) -> None:
        """Put the pinned version in uv's cache, so ``extract`` runs offline."""
        run_tool(
            [*self._uv_run(offline=False), "python", "-I", "-c", "import trafilatura"],
            "",
        )

    def _uv_run(self, *, offline: bool) -> list[str]:
        return [
            "uv", "run", "--no-project", "--isolated", "--quiet",
            *(["--offline"] if offline else []),
            "--python", sys.executable,
            "--with", f"trafilatura=={self.pinned}",
        ]  # fmt: skip


def parse_job_output(stdout: str, pinned: str) -> Extraction:
    """Read the JSON ``trafilatura_job.py`` prints, run at the ``pinned`` version."""
    output = read_json_object(stdout, ("markdown", "version"))
    if output["version"] != pinned:
        raise ExtractorError(f"ran trafilatura {output['version']}, want {pinned}")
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
        with _library_errors(
            "readability-lxml/xberg", Unparseable, html_to_markdown.ConversionError
        ):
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
        with _library_errors("markitdown", MarkItDownException):
            result = self._converter.convert_stream(
                io.BytesIO(page.html.encode()), stream_info=info
            )
        return Extraction(markdown=result.markdown or "")


CODE_LANGUAGE = re.compile(r"^(?:language|lang)-(.+)$")


def code_language(pre: Tag) -> str:
    """The language a ``<pre>`` declares: its own or its ``<code>``'s ``language-*`` class.

    The HTML spec's convention for code, written by Prism, Hugo/Chroma and
    highlight.js. ``""`` when the block declares none.
    """
    code = pre.find("code")
    for element in (pre, code):
        if element is None:
            continue
        for name in element.get("class") or []:
            if match := CODE_LANGUAGE.match(name):
                return match.group(1)
    return ""


@dataclass(frozen=True)
class ScopeMarkdownify:
    """The selector scope converted by markdownify, markitdown's HTML converter.

    markitdown's options and cleanup (ATX headings; ``script`` and ``style``
    removed) without its dependencies (magika, onnxruntime) or its subclass,
    plus two public options (ticket 06): images in table cells are kept, and a
    code block's language is read from its ``language-*`` class.
    """

    name: str = "scope-markdownify"
    family: str = "boundary+converter"
    command: str = (
        f"{DESCRIPTION} → markdownify (ATX headings; script, style removed;"
        " keep_inline_images_in=td,th; code_language_callback=language-*)"
    )

    def version(self) -> str:
        return f"markdownify {version('markdownify')}"

    def extract(self, page: Page) -> Extraction:
        soup = BeautifulSoup(scope(page.html), "html.parser")
        for element in soup(["script", "style"]):
            element.extract()
        # markdownify recurses over the DOM: a deeply nested page exceeds the limit.
        with _library_errors("markdownify", RecursionError):
            converter = markdownify.MarkdownConverter(
                heading_style=markdownify.ATX,
                keep_inline_images_in=["td", "th"],
                code_language_callback=code_language,
            )
            markdown = converter.convert_soup(soup)
        return Extraction(markdown=markdown.strip())


@dataclass(frozen=True)
class ScopeXberg:
    """The selector scope converted by xberg html-to-markdown, a dependency-free Rust wheel."""

    name: str = "scope-xberg"
    family: str = "boundary+converter"
    command: str = f"{DESCRIPTION} → html_to_markdown.convert(base_url)"

    def version(self) -> str:
        return f"html-to-markdown {version('html-to-markdown')}"

    def extract(self, page: Page) -> Extraction:
        options = html_to_markdown.ConversionOptions(
            extract_metadata=False, base_url=page.url
        )
        with _library_errors("xberg", html_to_markdown.ConversionError):
            markdown = html_to_markdown.convert(scope(page.html), options).content or ""
        return Extraction(markdown=markdown)
