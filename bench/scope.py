"""The selector scope: the boundary the ``scope-*`` configs convert.

A boundary with no heuristics, shared by every converter it feeds (htmd,
markdownify, xberg), so they are compared on the same HTML.
"""

from lxml import html as lxml_html


UTF8_PARSER = lxml_html.HTMLParser(encoding="utf-8")
SCOPE = "//main | //article | //*[@role='main']"
"""``main, article, [role=main]``, else ``body``."""
MIN_TEXT_SHARE = 0.1
"""Below this share of the body's text, the matches are not the main content.

Ticket 06: on the corpus the matches hold 0.25 or more of the body's text on
17 of 18 pages, and 0.03 on Percona, where the only matches are six
related-post ``article`` cards.
"""
DESCRIPTION = "scope(main, article, [role=main] | body; body if < 10 % of its text)"
VISIBLE_TEXT = (
    ".//text()[not(ancestor::script or ancestor::style or ancestor::noscript)]"
)


def scope(html: str) -> str:
    """The outermost elements matching ``SCOPE``, in document order, or the body.

    The body also when the matches hold less than ``MIN_TEXT_SHARE`` of its text.
    """
    # Bytes plus an explicit encoding: lxml refuses str input with an XML declaration.
    try:
        tree = lxml_html.document_fromstring(html.encode(), parser=UTF8_PARSER)
    except (
        lxml_html.etree.ParserError
    ):  # no element at all, e.g. an empty challenge body
        return ""
    matches = tree.xpath(SCOPE)
    matched = set(matches)
    outermost = [
        element
        for element in matches
        if not any(a in matched for a in element.iterancestors())
    ]
    body = tree.find("body")
    whole = body if body is not None else tree
    if not outermost or _text_length(outermost) < MIN_TEXT_SHARE * _text_length(
        [whole]
    ):
        outermost = [whole]
    return "\n".join(
        lxml_html.tostring(element, encoding="unicode") for element in outermost
    )


def _text_length(elements: list[lxml_html.HtmlElement]) -> int:
    """Characters of text a reader would see, whitespace runs counted as one."""
    return sum(
        len(" ".join("".join(element.xpath(VISIBLE_TEXT)).split()))
        for element in elements
    )
