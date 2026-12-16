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
HTML_MEDIA_TYPES = {"text/html", "application/xhtml+xml"}
"""What the pipeline processes. A response without ``Content-Type`` is let through."""
PDF_MEDIA_TYPE = "application/pdf"
PDF_SIGNATURE = b"%PDF-"
"""How a PDF starts, for those served as ``application/octet-stream`` or untyped."""


def gate(response: Response) -> tuple[Diagnostic, ...]:
    """Why ``response`` is not a page to extract, or ``()`` when it is.

    At most one diagnostic, the first that applies: a challenge whatever the
    status, then an error status, then a body that is not HTML.
    """
    for header, vendor in CHALLENGE_HEADERS.items():
        if value := response.headers.get(header):
            return (Diagnostic(Code.CHALLENGE, f"{vendor} ({header}: {value})"),)
    if response.status >= FIRST_ERROR_STATUS:
        return (Diagnostic(Code.HTTP_ERROR, _http_error_detail(response)),)
    media_type = response.media_type
    if media_type == PDF_MEDIA_TYPE or response.body.startswith(PDF_SIGNATURE):
        return (Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, "PDF, not processed"),)
    if media_type and media_type not in HTML_MEDIA_TYPES:
        return (
            Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, f"{media_type}, not processed"),
        )
    return ()


def _http_error_detail(response: Response) -> str:
    try:
        detail = HTTPStatus(response.status).phrase
    except ValueError:
        detail = "non-standard status"
    if retry_after := response.headers.get("retry-after"):
        detail += f"; Retry-After: {retry_after}"
    return detail
