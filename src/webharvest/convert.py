"""The converter stage: the ``Converter`` port, its default adapter, and code blocks' language.

The only stage behind a Protocol (ADR 0001): external tools enter the pipeline
as other ``Converter`` adapters. webharvest's own is ``Markdownify``.
"""

import re
from dataclasses import dataclass
from importlib.metadata import version
from typing import Protocol

import markdownify
from bs4 import BeautifulSoup, Comment, Doctype, NavigableString, PageElement, Tag


CODE_LANGUAGE = re.compile(r"^(?:language|lang)-(.+)$")
REMOVED_TAGS = ("script", "style")
"""Dropped with their content before converting: never text a reader sees."""
BLOCK_OPENER = re.compile(
    r"^([ \t]*)(#{1,6}(?=[ \t]|$)|[-+](?=[ \t]|$)|-+(?=[ \t]*$)|=+(?=[ \t]*$)"
    r"|>|\||`{3,}|~{3,}|\d{1,9}(?=[.)](?:[ \t]|$)))",
    re.MULTILINE,
)
"""Text that opens a Markdown block when a line starts with it.

An ATX heading, a bullet (markdownify escapes ``*``), a thematic break or
setext underline (a line of ``-`` or ``=``), a quote, a table row, a code
fence or an ordered list item (CommonMark).
"""
BLOCK_TAGS = frozenset(
    {"[document]", "p", "div", "article", "section", "blockquote", "ul", "ol", "li"}
    | {"dl", "dt", "dd", "table", "thead", "tbody", "tfoot", "tr", "td", "th"}
    | {"pre", "hr", "caption", "figcaption", "h1", "h2", "h3", "h4", "h5", "h6"}
)
"""The elements markdownify writes on lines of their own."""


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


class _FaithfulConverter(markdownify.MarkdownConverter):
    """markdownify's converter, without two ways it changes what the page says.

    It writes every image as ``![alt](src "title")``: markdownify writes an
    image in a heading, or in a table cell but not as the cell's own child, as
    its alt alone, a loss and an image saved under ``<slug>.images/`` that
    nothing links. It escapes the text that would open a Markdown block where a
    line starts (``BLOCK_OPENER``): markdownify writes ``<p>2019. A year</p>``
    as an ordered list item, which a reader and the loss detector read as one.
    """

    def convert_img(self, el: Tag, text: str, parent_tags: set[str]) -> str:
        # "_inline" is markdownify's mark for a heading's or table cell's content.
        # Its stub leaves out the convert_* methods its README documents overriding.
        return super().convert_img(el, text, parent_tags - {"_inline"})  # ty: ignore[missing-attribute]

    def process_text(
        self, el: NavigableString, parent_tags: set[str] | None = None
    ) -> str:
        # The stub leaves out process_text, which convert_* methods build on.
        text = super().process_text(el, parent_tags)  # ty: ignore[missing-attribute]
        if parent_tags and parent_tags & {"_noformat", "_inline"}:
            return text  # code, or a heading's or table cell's single line
        if self._starts_a_line(el):
            return BLOCK_OPENER.sub(_escape_block_opener, text)
        first, newline, rest = text.partition("\n")
        return first + newline + BLOCK_OPENER.sub(_escape_block_opener, rest)

    def _starts_a_line(self, node: PageElement) -> bool:
        """Whether markdownify writes ``node`` at the start of a Markdown line."""
        while (previous := _previous_written(node)) is None:
            parent = node.parent
            if parent is None or parent.name in BLOCK_TAGS:
                return True
            if self._writes_markup(parent):
                return False
            node = parent
        return self._ends_a_line(previous)

    def _ends_a_line(self, node: PageElement) -> bool:
        """Whether what markdownify writes for ``node`` ends a Markdown line."""
        while isinstance(node, Tag):
            if node.name == "br" or node.name in BLOCK_TAGS:
                return True
            if self._writes_markup(node):
                return False
            last = _last_written_child(node)
            if last is None:
                return False
            node = last
        return False

    def _writes_markup(self, tag: Tag) -> bool:
        """Whether markdownify writes ``tag`` with markup of its own (``**``, ``[``…)."""
        return getattr(self, f"convert_{tag.name}", None) is not None


def _escape_block_opener(match: re.Match[str]) -> str:
    indent, opener = match.groups()
    if opener[0].isdigit():
        return f"{indent}{opener}\\"
    return f"{indent}\\{opener}"


def _written(node: PageElement) -> bool:
    """Whether markdownify writes anything for ``node``: not a comment, doctype or blank text."""
    if isinstance(node, (Comment, Doctype)):
        return False
    return not isinstance(node, NavigableString) or bool(node.strip())


def _previous_written(node: PageElement) -> PageElement | None:
    previous = node.previous_sibling
    while previous is not None and not _written(previous):
        previous = previous.previous_sibling
    return previous


def _last_written_child(tag: Tag) -> PageElement | None:
    children = [child for child in tag.children if _written(child)]
    return children[-1] if children else None


@dataclass(frozen=True)
class Markdownify:
    """markdownify, with markitdown's cleanup and webharvest's options.

    Scripts and styles are dropped, a code block's language is read with
    ``code_language``, and the page's images and text are kept as they are (``_FaithfulConverter``).
    bs4 parses with ``"html.parser"`` only: lxml parsers belong to
    ``webharvest.dom``.
    """

    heading_style: str = markdownify.ATX

    @property
    def label(self) -> str:
        return f"markdownify {version('markdownify')}"

    def convert(self, html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        for element in soup(list(REMOVED_TAGS)):
            element.extract()
        converter = _FaithfulConverter(
            heading_style=self.heading_style, code_language_callback=code_language
        )
        # markdownify recurses over the DOM: a deeply nested page exceeds the limit.
        try:
            markdown = converter.convert_soup(soup)
        except RecursionError:
            raise ConversionError(
                "markdownify: the HTML nests deeper than Python's recursion limit"
            ) from None
        return markdown.strip()
