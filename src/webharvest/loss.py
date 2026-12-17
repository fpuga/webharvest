"""The loss detector: whether the Markdown may miss content of the main content.

Ticket 06, §8, refined by ADR 0001: it compares the converter's input with the
final Markdown, and reports what the agent must know about the result.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from lxml import html as lxml_html

from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import parse_fragment, visible_strings


WORD = re.compile(r"[^\W\d_]{4,}")
"""A word for the text coverage: a run of four or more letters, in any script."""
LINK_DESTINATION = re.compile(r"\]\([^)]*\)")
"""The ``(url "title")`` of a Markdown link or image: not text a reader sees."""
MIN_TEXT_COVERAGE = 0.9
"""The default ``min_text_coverage``, calibrated on the corpus by ticket 28.

``bench/RESULTS.md``'s "Loss detector" section shows the margins.
"""
MIN_COUNT = 3
"""The default ``min_count``, from ticket 06, §8."""
MAX_LOST_SHARE = 0.5
"""The default ``max_lost_share``, from ticket 06, §8, kept by ticket 28's calibration."""


class Structure(StrEnum):
    """A structure the loss detector counts, by the name ``suspected_loss`` gives it."""

    HEADING = "h1-h6"
    LIST_ITEM = "li"
    IMAGE = "img"
    TABLE_ROW = "tr"
    CODE_BLOCK = "pre"


_IN_CODE = "ancestor::pre"
_IN_CELL = "ancestor::td or ancestor::th"
_BLOCK_HELD_APART = f"ancestor::a or {_IN_CELL} or {_IN_CODE}"
"""Where Markdown cannot hold a block: in a link, a table cell or a code block."""
ELEMENTS = {
    Structure.HEADING: ".//*[self::h1 or self::h2 or self::h3 or self::h4 or self::h5"
    f" or self::h6][not({_BLOCK_HELD_APART})]",
    Structure.LIST_ITEM: f".//li[not({_BLOCK_HELD_APART})]"
    "[normalize-space(translate(., '\u00a0', ' ')) or .//img]",
    Structure.IMAGE: f".//img[not({_IN_CODE})]",
    Structure.TABLE_ROW: f".//tr[not({_IN_CELL} or {_IN_CODE})]",
    Structure.CODE_BLOCK: f".//pre[not({_BLOCK_HELD_APART})][string() or .//img]",
}
"""Each structure's elements in the main content, as a converter can write them.

Left out, because no converter can write them in Markdown: a heading, list or
code block in a link, a table cell or a code block; an image in a code block;
a table in a table cell or a code block. Left out too, because markdownify
writes nothing for them: a list item without text or image, a code block
without even whitespace.
"""

QUOTE_MARKERS = re.compile(r"^(?:[ \t]*>)+[ \t]?")
"""The ``>`` a line in a quote starts with: what follows is read as any other line."""
CONTAINER_MARKER = re.compile(
    r"[ \t]*(?:(?P<item>[-*+]|\d{1,9}[.)])(?:[ \t]+|$)|>[ \t]?|:[ \t]+)"
)
"""A list item's marker, a quote's ``>`` or a definition's ``:`` (markdownify's ``<dd>``).

Several may open one line: ``* + x``.
"""
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
HEADING = re.compile(r"[ \t]*#{1,6}(?:[ \t]|$)")
TABLE_ROW = re.compile(r"^[ \t]*\|")
TABLE_DELIMITER = re.compile(r"^[ \t]*\|?[ \t:|-]*-[ \t:|-]*$")


@dataclass(frozen=True)
class LossDetector:
    """Compares the converter's input with the final Markdown (ticket 06, §8).

    It runs two kinds of loss check: the text coverage, and one count per
    ``Structure``. A check fails when its value crosses its threshold.
    """

    min_text_coverage: float
    """The text coverage fails below this share of the main content's words."""
    min_count: int
    """A structure is checked when the main content has at least this many elements."""
    max_lost_share: float
    """A structure's count fails when over this share of its elements is missing."""

    def check(self, html: str, markdown: str) -> tuple[Diagnostic, ...]:
        """``no_content`` for empty Markdown, ``suspected_loss`` with the failed checks.

        ``html`` is the converter's input; ``markdown``, the final Markdown. The
        detail lists the failed checks in a fixed order, the coverage rounded
        down: ``text coverage 0.64; h1-h6 32→0; li 123→22``.
        """
        if not markdown.strip():
            return (Diagnostic(Code.NO_CONTENT, "the main content gave no Markdown"),)
        main_content = parse_fragment(html)
        failed = []
        coverage = _text_coverage(main_content, markdown)
        if coverage is not None and coverage < self.min_text_coverage:
            failed.append(f"text coverage {_floor(coverage)}")
        written = _markdown_counts(markdown)
        for structure, elements in ELEMENTS.items():
            source = len(main_content.xpath(elements))
            lost = source - written[structure]
            if source >= self.min_count and lost > self.max_lost_share * source:
                failed.append(f"{structure} {source}→{written[structure]}")
        if not failed:
            return ()
        return (Diagnostic(Code.SUSPECTED_LOSS, "; ".join(failed)),)


def _text_coverage(
    main_content: lxml_html.HtmlElement, markdown: str
) -> Fraction | None:
    """The share of the main content's words in ``markdown``; ``None`` without words.

    Each occurrence counts, and case is ignored. Text nodes are taken apart, so
    words in adjacent cells do not run together, and the Markdown's link and
    image destinations are left out.
    """
    source = _words(" ".join(visible_strings(main_content)))
    if not source:
        return None
    found = set(_words(LINK_DESTINATION.sub("]", markdown)))
    return Fraction(sum(word in found for word in source), len(source))


def _markdown_counts(markdown: str) -> Counter[Structure]:
    """How many of each structure ``markdown`` writes, in the syntax markdownify writes.

    ATX headings, bulleted or numbered list items, images, table rows and fenced
    code blocks, also indented, in a quote, or after a list item's or a
    definition's marker. Inside a code block, everything is code. Line
    patterns, not a parser: when to replace them with a CommonMark parser is a
    revisit trigger in ticket 28's map ("Markdown syntax in the loss detector").
    """
    counts: Counter[Structure] = Counter()
    fence = ""
    for line in markdown.splitlines():
        if fence:
            closing = FENCE.match(QUOTE_MARKERS.sub("", line, count=1))
            if closing and _closes(closing.group(1), fence):
                fence = ""
            continue
        items, content = _container_markers(line)
        counts[Structure.LIST_ITEM] += items
        if opening := FENCE.match(content):
            fence = opening.group(1)
            counts[Structure.CODE_BLOCK] += 1
            continue
        counts[Structure.HEADING] += bool(HEADING.match(content))
        is_row = TABLE_ROW.match(content) and not TABLE_DELIMITER.match(content)
        counts[Structure.TABLE_ROW] += bool(is_row)
        counts[Structure.IMAGE] += content.count("![")
    return counts


def _container_markers(line: str) -> tuple[int, str]:
    """How many list items ``line`` opens, and what follows its list and quote markers."""
    items = 0
    position = 0
    while marker := CONTAINER_MARKER.match(line, position):
        items += marker.group("item") is not None
        position = marker.end()
    return items, line[position:]


def _closes(closing: str, fence: str) -> bool:
    """Whether ``closing`` closes the block ``fence`` opened: same character, as long."""
    return closing[0] == fence[0] and len(closing) >= len(fence)


def _words(text: str) -> list[str]:
    return [word.casefold() for word in WORD.findall(text)]


def _floor(share: Fraction) -> str:
    """Two decimals, rounded down: a share below a threshold never reads as equal to it."""
    return f"{math.floor(share * 100) / 100:.2f}"


DEFAULT_LOSS_DETECTOR = LossDetector(
    min_text_coverage=MIN_TEXT_COVERAGE,
    min_count=MIN_COUNT,
    max_lost_share=MAX_LOST_SHARE,
)
