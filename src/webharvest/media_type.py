"""Media types: what a ``Content-Type`` says, and which kind of page it is.

The one owner of the media types webharvest processes, so that the gate, the
decoder and the harvest agree on what a text page is.
"""

HTML_MEDIA_TYPES = frozenset({"text/html", "application/xhtml+xml"})
"""What the HTML pipeline processes. A response without ``Content-Type`` is let through."""
TEXT_MEDIA_TYPES = frozenset({"text/plain", "text/markdown", "text/x-markdown"})
"""What is harvested as a text page, kept as served (``webharvest.passthrough``)."""


def parse_media_type(content_type: str) -> str:
    """A ``Content-Type`` value without its parameters, in lower case."""
    return content_type.partition(";")[0].strip().lower()


def is_text_page(media_type: str) -> bool:
    """Whether a response of ``media_type``, as ``parse_media_type`` gives it, is a text page."""
    return media_type in TEXT_MEDIA_TYPES
