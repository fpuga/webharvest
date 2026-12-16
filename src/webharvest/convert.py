"""The converter stage: the main content's HTML to Markdown.

The only stage behind a Protocol (ADR 0001): external tools enter the pipeline
as other ``Converter`` adapters. webharvest's own is ``Markdownify``.
"""

import re
from dataclasses import dataclass
from importlib.metadata import version
from typing import Protocol

import markdownify
from bs4 import BeautifulSoup, Tag


CODE_LANGUAGE = re.compile(r"^(?:language|lang)-(.+)$")
REMOVED_TAGS = ("script", "style")
"""Dropped with their content before converting: never text a reader sees."""


class ConversionError(Exception):
    """The converter could not convert the HTML it was given."""


class Converter(Protocol):
    @property
    def label(self) -> str:
        """The converter and its version, for the ``extractor`` frontmatter field."""
        ...

    def convert(self, html: str) -> str:
        """The Markdown of ``html``; raise ``ConversionError`` on failure."""
        ...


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
class Markdownify:
    """markdownify, with markitdown's cleanup and ticket 06's options.

    Scripts and styles are dropped, and a code block's language is read with
    ``code_language``. bs4 parses with ``"html.parser"`` only: lxml parsers
    belong to ``webharvest.dom``.
    """

    heading_style: str = markdownify.ATX
    keep_inline_images_in: tuple[str, ...] = ("td", "th")
    """Where images stay images; elsewhere in an inline context they become their alt."""

    @property
    def label(self) -> str:
        return f"markdownify {version('markdownify')}"

    def convert(self, html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        for element in soup(list(REMOVED_TAGS)):
            element.extract()
        converter = markdownify.MarkdownConverter(
            heading_style=self.heading_style,
            keep_inline_images_in=list(self.keep_inline_images_in),
            code_language_callback=code_language,
        )
        # markdownify recurses over the DOM: a deeply nested page exceeds the limit.
        try:
            markdown = converter.convert_soup(soup)
        except RecursionError:
            raise ConversionError(
                "markdownify: the HTML nests deeper than Python's recursion limit"
            ) from None
        return markdown.strip()
