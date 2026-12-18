"""The gate: whether a response holds a page to extract, before parsing it.

Pure, and separate from the fetcher, so that rendered and replayed responses go
through the same rules (ADR 0001).
"""

import codecs

from webharvest.decode import declared_encoding
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import Response
from webharvest.media_type import HTML_MEDIA_TYPES, is_text_page


FIRST_ERROR_STATUS = 400
CHALLENGE_HEADERS = {"x-amzn-waf-action": "AWS WAF", "cf-mitigated": "Cloudflare"}
"""Header a challenge sets, mapped to the vendor that sets it."""
BINARY_SNIFF_BYTES = 1445
"""How far a text body is looked at for a NUL byte: the WHATWG MIME Sniffing
standard's "resource header"."""
BYTE_ORDER_MARKS = (codecs.BOM_UTF8, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
"""A body that starts with one is text: the standard's rule checks them first."""
UTF16_ENCODINGS = frozenset({"utf-16le", "utf-16be"})
"""Encodings whose text has NUL bytes, by their WHATWG names."""
PDF_MEDIA_TYPE = "application/pdf"
PDF_SIGNATURE = b"%PDF-"
"""How a PDF starts, for those served as ``application/octet-stream`` or untyped."""


def gate(response: Response) -> tuple[Diagnostic, ...]:
    """Why ``response`` is not a page to harvest, or ``()`` when it is.

    At most one diagnostic, the first that applies: a challenge whatever the
    status, then an error status, then a PDF, then a text-typed body that is
    binary, then a body that is neither HTML nor text.
    """
    if blocked := challenge(response):
        return (blocked.after_retry(response.retried_after),)
    if response.status >= FIRST_ERROR_STATUS:
        error = Diagnostic(Code.HTTP_ERROR, _http_error_detail(response))
        return (error.after_retry(response.retried_after),)
    if reason := _unsupported(response):
        return (Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, reason),)
    return ()


def challenge(response: Response) -> Diagnostic | None:
    """The ``challenge`` diagnostic when ``response`` is a WAF or anti-bot block.

    By the header the vendor sets, whatever the status: AWS WAF answers 202.
    """
    for header, vendor in CHALLENGE_HEADERS.items():
        if value := response.headers.get(header):
            return Diagnostic(Code.CHALLENGE, f"{vendor} ({header}: {value})")
    return None


def _unsupported(response: Response) -> str | None:
    """Why a successful response's body is not processed, or ``None``."""
    media_type = response.media_type
    if media_type == PDF_MEDIA_TYPE or response.body.startswith(PDF_SIGNATURE):
        return "PDF, not processed"
    if is_text_page(media_type):
        return (
            f"{media_type}, binary body, not processed" if _binary(response) else None
        )
    if media_type and media_type not in HTML_MEDIA_TYPES:
        return f"{media_type}, not processed"
    return None


def _binary(response: Response) -> bool:
    """Whether a text-typed body holds a NUL byte in its first bytes.

    Never when it starts with a byte order mark, which the standard's rule for
    distinguishing text from binary checks first, nor when the header declares
    UTF-16, whose text has NUL bytes: a browser does not sniff a body whose
    ``Content-Type`` declares a charset other than ISO-8859-1 or UTF-8.
    """
    if response.body.startswith(BYTE_ORDER_MARKS):
        return False
    encoding = declared_encoding(response.headers.get("content-type", ""))
    if encoding is not None and encoding.name in UTF16_ENCODINGS:
        return False
    return b"\x00" in response.body[:BINARY_SNIFF_BYTES]


def _http_error_detail(response: Response) -> str:
    detail = response.reason_phrase
    if retry_after := response.headers.get("retry-after"):
        detail += f"; Retry-After: {retry_after}"
    return detail
