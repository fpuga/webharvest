"""Diagnostics: coded, documented facts about one URL, and the closed list of their codes.

The codes are the closed list of the output contract (``webharvest help
diagnostics``); the outcome a code goes with is decided where it is reported,
not here.
"""

from dataclasses import dataclass, replace
from enum import StrEnum


class Code(StrEnum):
    """A diagnostic code. Closed: adding one changes the output contract."""

    # A page that failed: the site or the network prevented getting content.
    DNS_ERROR = "dns_error"
    CONNECT_TIMEOUT = "connect_timeout"
    READ_TIMEOUT = "read_timeout"
    CONNECTION_ERROR = "connection_error"
    TLS_ERROR = "tls_error"
    HTTP_ERROR = "http_error"
    CHALLENGE = "challenge"
    RENDER_ERROR = "render_error"
    RENDER_UNAVAILABLE = "render_unavailable"
    """Also on a harvested page, whose static content was kept."""
    NO_CONTENT = "no_content"
    WAYBACK_UNAVAILABLE = "wayback_unavailable"
    # A page that was skipped: webharvest chose not to process it.
    ROBOTS_DISALLOWED = "robots_disallowed"
    UNSUPPORTED_CONTENT_TYPE = "unsupported_content_type"
    MAX_PAGES_REACHED = "max_pages_reached"
    DUPLICATE = "duplicate"
    """A discovered URL that ended where a page of the harvest was harvested."""
    # A page that was harvested: what its content may be missing, or where it came from.
    SUSPECTED_LOSS = "suspected_loss"
    IMAGE_EVIDENCE = "image_evidence"
    RENDERED = "rendered"
    WAYBACK = "wayback"
    IMAGE_DOWNLOAD_FAILED = "image_download_failed"


@dataclass(frozen=True)
class Diagnostic:
    code: Code
    detail: str
    """Free text for the agent: a reason phrase, a vendor, the failed loss checks."""

    def after_retry(self, waited: float | None) -> Diagnostic:
        """This diagnostic, said of a second attempt made ``waited`` seconds later.

        Its detail ends ``; retried once after 20 s``, in whole seconds; itself
        when ``waited`` is ``None``, for a first attempt.
        """
        if waited is None:
            return self
        return replace(self, detail=f"{self.detail}; retried once after {waited:.0f} s")


def find(diagnostics: tuple[Diagnostic, ...], code: Code) -> Diagnostic | None:
    """The first diagnostic of ``code`` among ``diagnostics``, else ``None``."""
    return next((each for each in diagnostics if each.code is code), None)
