"""The Markdown syntax the scorer reads: plain matching, visible text, images, links, fences.

The rules are the ones in ``corpus/README.md`` ("expect keys and matching rules").
Pure functions and patterns: no I/O.
"""

import re


ASCII_WHITESPACE = re.compile(r"[ \t\n\r\f\v]+")
BACKSLASH_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")

# A link destination: <…> (may hold spaces), or no spaces with one level of
# balanced parentheses, as CommonMark allows; then an optional "title".
_DESTINATION = r"""(?:<([^<>\n]*)>|((?:[^\s()<>]|\([^\s()]*\))*))(?:\s+"[^"]*")?"""
# ![alt](src): alt may hold escaped brackets.
IMAGE = re.compile(rf"!\[((?:\\.|[^\]\\])*)\]\(\s*{_DESTINATION}\s*\)")
# [text](href), not preceded by "!"; text may nest one level of brackets (an image).
LINK = re.compile(
    rf"(?<!!)\[((?:\\.|\[(?:\\.|[^\]\\])*\]\((?:[^()]|\([^()]*\))*\)|[^\[\]\\])*)\]\(\s*{_DESTINATION}\s*\)"
)
AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")
HTML_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
HTML_ATTR = re.compile(r"""\b(alt|src)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
# Fences may be indented any amount: inside list items they sit 4+ spaces deep.
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*([^\n`]*)$", re.MULTILINE)


def plain(text: str) -> str:
    """Plain matching: drop Markdown backslash escapes, collapse ASCII whitespace."""
    return ASCII_WHITESPACE.sub(" ", BACKSLASH_ESCAPE.sub(r"\1", text))


def images(markdown: str) -> list[tuple[str, str]]:
    """Return ``(alt, src)`` for every Markdown image."""
    return [
        (m.group(1), m.group(2) or m.group(3) or "") for m in IMAGE.finditer(markdown)
    ]


def links(markdown: str) -> list[tuple[str, str]]:
    """Return ``(text, href)`` for every Markdown link that is not an image."""
    return [
        (m.group(1), m.group(2) or m.group(3) or "") for m in LINK.finditer(markdown)
    ]


def visible(text: str) -> str:
    """Text of a Markdown fragment as a reader sees it: link text, no emphasis."""
    text = LINK.sub(lambda m: m.group(1), text)
    text = re.sub(r"(\*\*|__|\*|`)", "", text)
    return plain(text).strip()


def fenced_blocks(markdown: str) -> list[tuple[str, str]]:
    """Return ``(info string, content)`` for every fenced code block."""
    blocks: list[tuple[str, str]] = []
    position = 0
    while opening := FENCE.search(markdown, position):
        fence, info = opening.group(1), opening.group(2).strip()
        closing = re.compile(
            rf"^[ \t]*{fence[0]}{{{len(fence)},}}[ \t]*$", re.MULTILINE
        )
        end = closing.search(markdown, opening.end())
        content_end = end.start() if end else len(markdown)
        blocks.append((info, markdown[opening.end() : content_end]))
        position = end.end() if end else len(markdown)
    return blocks
