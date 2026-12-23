"""The parsed page: the one lxml tree the stages share, its visible and noscript text.

This is the only module that creates lxml parsers (ruff ``TID251`` bans them
elsewhere in ``src/``), one per thread: a thread whose first parse goes through
a parser shared with other threads adopts their libxml2 dictionary, and the
threads then corrupt it.
"""

import re
import threading
from collections.abc import Iterable
from dataclasses import dataclass

from lxml import html as lxml_html

from webharvest.url import resolve


EMPTY_DOCUMENT = b"<html><body></body></html>"
SOURCE_DOCTYPE = re.compile(
    r"\A\ufeff?\s*(?:<\?xml[^>]*>\s*)?(?:<!--.*?-->\s*)*(?P<doctype><!doctype[^>]*>)",
    re.IGNORECASE | re.DOTALL,
)
"""A doctype at the start of the source, after a BOM, XML declaration or comments."""
VISIBLE_TEXT = (
    ".//text()[not(ancestor::script or ancestor::style or ancestor::noscript)]"
)
NOSCRIPT_TEXT = (
    ".//text()[ancestor::noscript and not(ancestor::script or ancestor::style)]"
)
_local = threading.local()


@dataclass(frozen=True)
class Dom:
    """A parsed page. The tree is mutable: the pre-pass changes it in place."""

    root: lxml_html.HtmlElement
    """The ``<html>`` element."""
    url: str
    """The page's final URL, after redirects."""
    base_url: str
    """What relative URLs resolve against: ``<base href>`` resolved against the page URL."""
    had_doctype: bool
    """Whether the source started with a doctype (lxml reports one for every page)."""


def parse(html: str, url: str) -> Dom:
    """Parse ``html``, whose final URL (after redirects) is ``url``.

    Input with no element at all (an empty challenge body, a lone comment)
    gives an empty document, which reaches ``no_content`` by the normal path.
    """
    source_doctype = SOURCE_DOCTYPE.match(html)
    # Bytes plus an explicit encoding: lxml refuses str input with an XML declaration.
    try:
        root = lxml_html.document_fromstring(html.encode(), parser=_parser())
    except lxml_html.etree.ParserError:
        # Keep the source's doctype: without one lxml would invent its HTML 4 default.
        doctype = source_doctype.group("doctype").encode() if source_doctype else b""
        root = lxml_html.document_fromstring(doctype + EMPTY_DOCUMENT, parser=_parser())
    return Dom(
        root,
        url=url,
        base_url=_base_url(root, url),
        had_doctype=source_doctype is not None,
    )


def parse_fragment(html: str) -> lxml_html.HtmlElement:
    """Parse ``html`` that is not a whole page, such as serialised main content.

    Its elements are the children of one container ``<div>``, empty for ``""``.
    """
    return lxml_html.fragment_fromstring(html, create_parent="div", parser=_parser())


def serialise(dom: Dom) -> str:
    """The whole document as HTML, with a doctype only if the source had one."""
    doctype = dom.root.getroottree().docinfo.doctype if dom.had_doctype else None
    return lxml_html.tostring(dom.root, encoding="unicode", doctype=doctype)


def serialise_elements(elements: Iterable[lxml_html.HtmlElement]) -> str:
    """The elements as HTML, one per line, in the order given.

    Without their tails: the text that follows an element is outside it.
    """
    return "\n".join(
        lxml_html.tostring(element, encoding="unicode", with_tail=False)
        for element in elements
    )


def visible_strings(element: lxml_html.HtmlElement) -> list[str]:
    """Each text node a reader would see in ``element``, in document order."""
    return [str(text) for text in element.xpath(VISIBLE_TEXT)]


def visible_text(element: lxml_html.HtmlElement) -> str:
    """The text a reader would see in ``element``, whitespace runs as one space."""
    return _joined(visible_strings(element))


def noscript_text(element: lxml_html.HtmlElement) -> str:
    """The text only a reader without JavaScript would see in ``element``.

    What ``visible_text`` leaves out of a ``<noscript>``, inside or around
    ``element``, whitespace runs as one space.
    """
    return _joined(element.xpath(NOSCRIPT_TEXT))


def _joined(strings: Iterable[str]) -> str:
    return " ".join("".join(strings).split())


def _base_url(root: lxml_html.HtmlElement, url: str) -> str:
    """The first ``<base href>`` resolved against ``url``, else ``url`` (HTML spec)."""
    hrefs = root.xpath("(//base[@href])[1]/@href")
    return resolve(url, hrefs[0].strip()) if hrefs else url


def _parser() -> lxml_html.HTMLParser:
    """This thread's parser."""
    parser = getattr(_local, "parser", None)
    if parser is None:
        parser = _local.parser = lxml_html.HTMLParser(encoding="utf-8")
    return parser
