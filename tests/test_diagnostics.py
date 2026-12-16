import pytest

from webharvest.diagnostics import Code, Diagnostic


pytestmark = pytest.mark.unit

OUTPUT_CONTRACT_CODES = {
    # failed
    "dns_error",
    "connect_timeout",
    "read_timeout",
    "connection_error",
    "tls_error",
    "http_error",
    "challenge",
    "render_error",
    "render_unavailable",
    "no_content",
    "wayback_unavailable",
    # skipped
    "robots_disallowed",
    "unsupported_content_type",
    "max_pages_reached",
    # harvested
    "suspected_loss",
    "image_evidence",
    "rendered",
    "wayback",
    "image_download_failed",
}
"""Ticket 04, "Diagnostic codes"."""


class TestCode:
    def test_is_the_closed_list_of_the_output_contract(self):
        assert {code.value for code in Code} == OUTPUT_CONTRACT_CODES

    def test_an_unknown_code_is_refused(self):
        with pytest.raises(ValueError, match="http_404"):
            Code("http_404")


class TestDiagnostic:
    def test_has_a_code_and_a_free_text_detail(self):
        diagnostic = Diagnostic(Code.HTTP_ERROR, "Not Found")

        assert (diagnostic.code, diagnostic.detail) == ("http_error", "Not Found")
