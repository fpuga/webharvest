"""Main content: the part of a page that webharvest converts to Markdown (``CONTEXT.md``).

The region the page marks as its main one, or the whole body when it marks none
or the marked region holds too little of the body's text (ticket 06, §5).
"""

from dataclasses import dataclass

from lxml import html as lxml_html

from webharvest.dom import Dom, visible_text


MARKED_REGIONS = ("//main", "//article", "//*[@role='main']")
"""``main``, ``article`` and ``[role=main]``: how a page marks its main region."""
MIN_TEXT_SHARE = 0.1
"""Below this share of the body's text, the marked region is not the main content.

Ticket 06: on the corpus the matches hold 0.25 or more of the body's text on
17 of 18 pages, and 0.03 on Percona, where the only matches are six
related-post ``article`` cards.
"""


@dataclass(frozen=True)
class Selection:
    """The main content of one page."""

    elements: tuple[lxml_html.HtmlElement, ...]
    """In document order; none of them inside another."""
    marked: bool
    """``True`` for the page's marked region, ``False`` for the whole body."""


@dataclass(frozen=True)
class MainContent:
    """Selects the outermost elements that match ``selectors``, else the body."""

    selectors: tuple[str, ...]
    """XPath expressions for the marked region; ``()`` always selects the body."""
    min_text_share: float
    """The body instead when the matches hold less than this share of its visible text."""

    def select(self, dom: Dom) -> Selection:
        body = dom.root.find("body")
        body_only = (body if body is not None else dom.root,)
        matches = self._outermost_matches(dom)
        body_share = self.min_text_share * _text_length(body_only)
        if matches and _text_length(matches) >= body_share:
            return Selection(matches, marked=True)
        return Selection(body_only, marked=False)

    def _outermost_matches(self, dom: Dom) -> tuple[lxml_html.HtmlElement, ...]:
        if not self.selectors:
            return ()
        matches = dom.root.xpath(" | ".join(self.selectors))
        matched = set(matches)
        return tuple(
            element
            for element in matches
            if not any(ancestor in matched for ancestor in element.iterancestors())
        )


def _text_length(elements: tuple[lxml_html.HtmlElement, ...]) -> int:
    """Characters of text a reader would see, whitespace runs counted as one."""
    return sum(len(visible_text(element)) for element in elements)


DEFAULT_MAIN_CONTENT = MainContent(
    selectors=MARKED_REGIONS, min_text_share=MIN_TEXT_SHARE
)
"""The rule ``DEFAULT_EXTRACTOR`` uses, for readers that need the main content alone."""
