"""The loss detector: whether the Markdown may miss content of the main content.

Ticket 06, §8, refined by ADR 0001: it compares the converter's input with the
final Markdown, and reports what the agent must know about the result.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from lxml import html as lxml_html

from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import parse_fragment, visible_strings


WORD = re.compile(r"[^\W\d_]{4,}")
"""A word for the text coverage: a run of four or more letters, in any script."""
LINK_DESTINATION = re.compile(r"\]\([^)]*\)")
"""The ``(url "title")`` of a Markdown link or image: not text a reader sees."""
MIN_TEXT_COVERAGE = 0.9
"""Below this share of the main content's words in the Markdown, text is missing.

Ticket 28: markdownify keeps 0.99 or more on every corpus page with words;
xberg's real losses keep 0.89 down to 0 (its ``<form>``).
"""
MIN_COUNT = 3
"""A structure is judged from this many elements in the main content (ticket 06, §8)."""
MAX_LOST_SHARE = 0.5
"""Over this share of a structure's elements missing from the Markdown, it was lost.

Ticket 28: on the corpus, markdownify loses at most 1 of 23 list items (an
empty one); the structures htmd and xberg lose there lose two thirds or more.
"""

_IN_CODE = "ancestor::pre"
_IN_CELL = "ancestor::td or ancestor::th"
_BLOCK_HELD_APART = f"ancestor::a or {_IN_CELL} or {_IN_CODE}"
"""Where Markdown cannot hold a block: in a link, a table cell or a code block."""
STRUCTURES = {
    "h1-h6": ".//*[self::h1 or self::h2 or self::h3 or self::h4 or self::h5 or self::h6]"
    f"[not({_BLOCK_HELD_APART})]",
    "li": f".//li[not({_BLOCK_HELD_APART})]",
    "img": f".//img[not({_IN_CODE})]",
    "tr": f".//tr[not({_IN_CELL} or {_IN_CODE})]",
    "pre": f".//pre[not({_BLOCK_HELD_APART})]",
}
"""Each counted structure, by the name the detail gives it, and its elements.

What Markdown cannot hold is left out, because no converter can write it: a
heading, list or code block in a link, a table cell or a code block; an image
in a code block; a table in a table cell or a code block.
"""

QUOTE_MARKERS = re.compile(r"^(?:[ \t]*>)+[ \t]?")
"""The ``>`` a line in a quote starts with: what follows is read as any other line."""
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
LIST_ITEM = re.compile(r"^[ \t]*(?:[-*+]|\d{1,9}[.)])(?:[ \t]|$)")
CONTAINER_MARKERS = re.compile(r"^[ \t]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+|>[ \t]?)*")
"""The list markers and quote markers a line may start with, before a heading."""
HEADING = re.compile(r"#{1,6}(?:[ \t]|$)")
TABLE_ROW = re.compile(r"^[ \t]*\|")
TABLE_DELIMITER = re.compile(r"^[ \t]*\|?[ \t:|-]*-[ \t:|-]*$")


@dataclass(frozen=True)
class LossDetector:
    """Compares the converter's input with the final Markdown (ticket 06, §8)."""

    min_text_coverage: float
    """Below this share of the main content's words found in the Markdown, it lost text."""
    min_count: int
    """A structure is judged when the main content has at least this many elements."""
    max_lost_share: float
    """A structure was lost when over this share of its elements is not in the Markdown."""

    def check(self, html: str, markdown: str) -> tuple[Diagnostic, ...]:
        """``no_content`` for empty Markdown, ``suspected_loss`` with the signals that fired.

        ``html`` is the converter's input; ``markdown``, the final Markdown. The
        detail lists the signals in a fixed order, the coverage rounded down:
        ``text coverage 0.64; h1-h6 32→0; li 123→22``.
        """
        if not markdown.strip():
            return (Diagnostic(Code.NO_CONTENT, "the main content gave no Markdown"),)
        main_content = parse_fragment(html)
        signals = []
        coverage = _text_coverage(main_content, markdown)
        if coverage is not None and coverage < self.min_text_coverage:
            signals.append(f"text coverage {_floor(coverage)}")
        written = _markdown_counts(markdown)
        for name, elements in STRUCTURES.items():
            source = len(main_content.xpath(elements))
            lost = source - written[name]
            if source >= self.min_count and lost > self.max_lost_share * source:
                signals.append(f"{name} {source}→{written[name]}")
        if not signals:
            return ()
        return (Diagnostic(Code.SUSPECTED_LOSS, "; ".join(signals)),)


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


def _markdown_counts(markdown: str) -> Counter[str]:
    """How many of each structure ``markdown`` writes, in the syntax markdownify writes.

    ATX headings, bulleted or numbered list items, images, table rows and fenced
    code blocks, also in a quote. Inside a code block, everything is code.
    Line patterns, not a parser: when to replace them with a CommonMark parser
    is a revisit trigger in ticket 28's map ("Markdown syntax in the loss detector").
    """
    counts: Counter[str] = Counter()
    fence = ""
    for quoted in markdown.splitlines():
        line = QUOTE_MARKERS.sub("", quoted, count=1)
        marker = FENCE.match(line)
        if fence:
            closing = marker and marker.group(1)
            if closing and closing[0] == fence[0] and len(closing) >= len(fence):
                fence = ""
            continue
        if marker:
            fence = marker.group(1)
            counts["pre"] += 1
            continue
        counts["li"] += bool(LIST_ITEM.match(line))
        after_markers = CONTAINER_MARKERS.sub("", line, count=1)
        counts["h1-h6"] += bool(HEADING.match(after_markers))
        is_row = TABLE_ROW.match(line) and not TABLE_DELIMITER.match(line)
        counts["tr"] += bool(is_row)
        counts["img"] += line.count("![")
    return counts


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
