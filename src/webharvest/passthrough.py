"""Text pages: plain text and Markdown kept as served, their own frontmatter fenced.

Pure. Nothing is extracted: the text's line endings and its last newline are
normalised, and the document's own YAML frontmatter, if it starts with one, is
fenced as a ``yaml`` code block, so that the page's file has one frontmatter,
webharvest's, and the source's stays visible. The only metadata read is the
title. Links and images stay as served: relative ones are relative to the
page's ``final_url``.
"""

import json
import re

from webharvest.diagnostics import Code, Diagnostic
from webharvest.extract import Extraction
from webharvest.metadata import Metadata


BYTE_ORDER_MARK = "\ufeff"
LINE_BREAK = re.compile(r"\r\n?")
"""A CRLF or a lone CR, written as LF."""
OPENING_LINE = "---"
"""How a frontmatter block starts: the document's first line, trailing spaces aside."""
CLOSING_LINES = frozenset({"---", "..."})
"""How YAML ends a document, and so a frontmatter block."""
MIN_FENCE = 3
"""The shortest code fence CommonMark allows."""
BACKTICK_RUN = re.compile(r"`+")
"""A run of backticks inside the frontmatter, which the fence must outlast."""
TITLE_KEY = re.compile(r"title:(?:[ \t]+(.*))?")
"""A top-level ``title`` key; its value is read only on the same line."""
MULTILINE_OR_FLOW_STARTS = ("|", ">", "[", "{")
"""How block scalars and flow collections start: not a one-line title."""
PLAIN_COMMENT = re.compile(r"[ \t]+#.*")
QUOTED_LINE = re.compile(r" {0,3}>")
"""A blockquote line (CommonMark): an agent-directed notice some sites put before
the heading, such as Mintlify's ``> ## Documentation Index``."""
ATX_H1 = re.compile(r" {0,3}#[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*")
"""A level-1 ATX heading (CommonMark), its optional closing sequence left out."""


def passthrough(text: str, media_type: str) -> Extraction:
    """``text``, served as ``media_type``, as a page's Markdown.

    ``no_content`` when nothing but blank lines is left, also once the
    document's own frontmatter is set aside.
    """
    text = LINE_BREAK.sub("\n", text.removeprefix(BYTE_ORDER_MARK))
    frontmatter, document = _split_frontmatter(text.split("\n"))
    extractor = f"passthrough({media_type})"
    if not "".join(document).strip():
        if frontmatter:
            detail = "the text holds only its own frontmatter"
        else:
            detail = "the text is empty"
        return Extraction(
            markdown="",
            metadata=Metadata(),
            extractor=extractor,
            diagnostics=(Diagnostic(Code.NO_CONTENT, detail),),
        )
    lines = [*_fenced(frontmatter), *document] if frontmatter else document
    return Extraction(
        markdown="\n".join(lines).rstrip("\n") + "\n",
        metadata=Metadata(title=_title(frontmatter, document)),
        extractor=extractor,
        diagnostics=(),
    )


def _split_frontmatter(lines: list[str]) -> tuple[list[str], list[str]]:
    """The leading ``---`` … ``---``/``...`` block, delimiters included, and the rest."""
    if lines[0].rstrip(" \t") != OPENING_LINE:
        return [], lines
    for index, line in enumerate(lines[1:], start=1):
        if line.rstrip(" \t") in CLOSING_LINES:
            return lines[: index + 1], lines[index + 1 :]
    return [], lines


def _fenced(block: list[str]) -> list[str]:
    """``block`` in a ``yaml`` code fence longer than any backtick run inside it."""
    longest = max(
        (len(run) for run in BACKTICK_RUN.findall("\n".join(block))), default=0
    )
    fence = "`" * max(MIN_FENCE, longest + 1)
    return [f"{fence}yaml", *block, fence]


def _title(frontmatter: list[str], document: list[str]) -> str | None:
    """The frontmatter's ``title``, else the document's leading ``# …`` heading."""
    return _frontmatter_title(frontmatter) or _heading_title(document)


def _frontmatter_title(frontmatter: list[str]) -> str | None:
    """The first top-level ``title`` with a one-line value, delimiter lines aside."""
    for line in frontmatter[1:-1]:
        match = TITLE_KEY.fullmatch(line)
        value = _yaml_scalar(match.group(1) or "") if match else None
        if value:
            return value
    return None


def _heading_title(document: list[str]) -> str | None:
    """The text of the document's first level-1 heading, if only blank and quoted lines precede it."""
    first_unquoted_line = next(
        (line for line in document if line.strip() and not QUOTED_LINE.match(line)), ""
    )
    match = ATX_H1.fullmatch(first_unquoted_line)
    return (match.group(1).strip() or None) if match else None


def _yaml_scalar(value: str) -> str | None:
    """A one-line YAML scalar as text: plain, single- or double-quoted."""
    value = value.strip()
    if not value or value.startswith(MULTILINE_OR_FLOW_STARTS):
        return None
    if len(value) > 1 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'").strip() or None
    if len(value) > 1 and value[0] == value[-1] == '"':
        try:
            # YAML's double-quoted escapes are a superset of JSON's.
            return str(json.loads(value)).strip() or None
        except json.JSONDecodeError:
            return value[1:-1].strip() or None
    return PLAIN_COMMENT.sub("", value).strip() or None
