"""Decoding: a response's bytes to text, with the encoding a browser would pick.

One stage for every response that goes on to be processed, shared by ``harvest``
and the bench. The declared media type picks the rule: today only HTML's, the
one for any response the gate lets through.
"""

import codecs
import re


HEADER_CHARSET = re.compile(r"""charset\s*=\s*["']?([^\s;"']+)""", re.IGNORECASE)
META_CHARSET = re.compile(
    rb"""<meta[^>]*?charset\s*=\s*["']?([^\s;"'/>]+)""", re.IGNORECASE
)
PRESCAN_BYTES = 1024
"""How far a browser looks for ``<meta charset>`` (HTML standard, "prescan")."""
DEFAULT_ENCODING = "utf-8"


def decode(body: bytes, content_type: str) -> str:
    """``body`` as text; ``content_type`` is the header's value, ``""`` without one.

    For HTML: the header's charset, else a ``<meta charset>`` in the first
    ``PRESCAN_BYTES``, else UTF-8, skipping a label Python does not know.
    Bytes that do not decode become U+FFFD.
    """
    header = HEADER_CHARSET.search(content_type)
    meta = META_CHARSET.search(body[:PRESCAN_BYTES])
    labels = (
        header.group(1) if header else None,
        meta.group(1).decode("ascii", "replace") if meta else None,
    )
    return body.decode(_known_encoding(labels), errors="replace")


def _known_encoding(labels: tuple[str | None, ...]) -> str:
    """The first label Python knows, as its codec name; else UTF-8."""
    for label in labels:
        if not label:
            continue
        try:
            return codecs.lookup(label).name
        except LookupError:
            continue
    return DEFAULT_ENCODING
