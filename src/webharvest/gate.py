"""The gate: whether a response holds a page to extract, before parsing it.

Pure, and separate from the fetcher, so that rendered and replayed responses go
through the same rules (ADR 0001).
"""

from http import HTTPStatus

from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import Response


FIRST_ERROR_STATUS = 400
CHALLENGE_HEADERS = {"x-amzn-waf-action": "AWS WAF", "cf-mitigated": "Cloudflare"}
"""Header a challenge sets, mapped to the vendor that sets it."""
HTML_MEDIA_TYPES = frozenset({"text/html", "application/xhtml+xml"})
"""What the HTML pipeline processes. A response without ``Content-Type`` is let through."""
TEXT_MEDIA_TYPES = frozenset({"text/plain", "text/markdown", "text/x-markdown"})
"""What is harvested as a text page, kept as served (``webharvest.passthrough``)."""
BINARY_SNIFF_BYTES = 1445
"""How far a text body is looked at for a NUL byte: the WHATWG MIME Sniffing
standard's "resource header"."""
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")
"""Byte order marks of UTF-16 text, whose NUL bytes do not make it binary."""
PDF_MEDIA_TYPE = "application/pdf"
PDF_SIGNATURE = b"%PDF-"
"""How a PDF starts, for those served as ``application/octet-stream`` or untyped."""


def gate(response: Response) -> tuple[Diagnostic, ...]:
    """Why ``response`` is not a page to harvest, or ``()`` when it is.

    At most one diagnostic, the first that applies: a challenge whatever the
    status, then an error status, then a PDF, then a text-typed body that is
    binary, then a body that is neither HTML nor text.
    """
    for header, vendor in CHALLENGE_HEADERS.items():
        if value := response.headers.get(header):
            return (Diagnostic(Code.CHALLENGE, f"{vendor} ({header}: {value})"),)
    if response.status >= FIRST_ERROR_STATUS:
        return (Diagnostic(Code.HTTP_ERROR, _http_error_detail(response)),)
    if reason := _unsupported(response):
        return (Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, reason),)
    return ()


def _unsupported(response: Response) -> str | None:
    """Why a successful response's body is not processed, or ``None``."""
    media_type = response.media_type
    if media_type == PDF_MEDIA_TYPE or response.body.startswith(PDF_SIGNATURE):
        return "PDF, not processed"
    if media_type in TEXT_MEDIA_TYPES and _binary(response.body):
        return f"{media_type}, binary body, not processed"
    if media_type and media_type not in HTML_MEDIA_TYPES | TEXT_MEDIA_TYPES:
        return f"{media_type}, not processed"
    return None


def _binary(body: bytes) -> bool:
    """Whether a text-typed ``body`` holds a NUL byte in its first bytes.

    UTF-16 text has NUL bytes; it is told apart by its byte order mark, which
    the standard's rule for distinguishing text from binary also checks first.
    """
    return not body.startswith(UTF16_BOMS) and b"\x00" in body[:BINARY_SNIFF_BYTES]


def _http_error_detail(response: Response) -> str:
    try:
        detail = HTTPStatus(response.status).phrase
    except ValueError:
        detail = "non-standard status"
    if retry_after := response.headers.get("retry-after"):
        detail += f"; Retry-After: {retry_after}"
    return detail
