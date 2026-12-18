"""Decoding: a response's bytes to text, with the encoding a browser would pick.

One stage for every response that goes on to be processed, shared by ``harvest``
and the bench. It takes the whole ``Content-Type`` so that the declared media
type can pick the rule: a text page's (``is_text_page``) has no ``<meta>``
prescan, since its text is not markup; every other response the gate lets
through is HTML, typed or not.

Labels are resolved by ``webencodings``, which implements the WHATWG Encoding
standard's table: ``iso-8859-1`` means windows-1252, as it does in a browser,
and a Python codec the standard does not list (``base64``, ``utf-7``) is an
unknown label.
"""

import re

import webencodings

from webharvest.media_type import is_text_page, parse_media_type


HEADER_CHARSET = re.compile(r"""charset\s*=\s*["']?([^\s;"']+)""", re.IGNORECASE)
META_CHARSET = re.compile(
    rb"""<meta[^>]*?charset\s*=\s*["']?([^\s;"'/>]+)""", re.IGNORECASE
)
PRESCAN_BYTES = 1024
"""How far a browser looks for ``<meta charset>`` (HTML standard, "prescan")."""
META_OVERRIDES = {
    "utf-16be": webencodings.UTF8,
    "utf-16le": webencodings.UTF8,
    "x-user-defined": webencodings.lookup("windows-1252"),
}
"""What the prescan takes a ``<meta>`` encoding to mean: bytes that ASCII markup
was read from cannot be UTF-16 (HTML standard, "prescan a byte stream")."""


def decode(body: bytes, content_type: str) -> str:
    """``body`` as text; ``content_type`` is the header's value, ``""`` without one.

    A byte order mark (UTF-8 or UTF-16), else the header's charset, else, for
    HTML only, a ``<meta charset>`` in the first ``PRESCAN_BYTES``, else UTF-8,
    skipping a label the standard does not know. The mark is not part of the
    text; bytes that do not decode become U+FFFD.
    """
    encoding = declared_encoding(content_type)
    if encoding is None and not is_text_page(parse_media_type(content_type)):
        encoding = _meta_encoding(body)
    text, _ = webencodings.decode(body, encoding or webencodings.UTF8)
    return text


def declared_encoding(content_type: str) -> webencodings.Encoding | None:
    """The encoding ``content_type``'s charset names, or ``None`` without a known one."""
    match = HEADER_CHARSET.search(content_type)
    return webencodings.lookup(match.group(1)) if match else None


def _meta_encoding(body: bytes) -> webencodings.Encoding | None:
    match = META_CHARSET.search(body[:PRESCAN_BYTES])
    if not match:
        return None
    encoding = webencodings.lookup(match.group(1).decode("ascii", "replace"))
    return META_OVERRIDES.get(encoding.name, encoding) if encoding else None
