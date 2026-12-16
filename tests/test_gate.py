import pytest

from tests.helpers import challenge_response, html_response
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import Response
from webharvest.gate import gate


pytestmark = pytest.mark.unit


def test_an_html_page_passes_the_gate():
    assert gate(html_response("https://example.org/")) == ()


@pytest.mark.parametrize(
    ("status", "reason"),
    [(404, "Not Found"), (403, "Forbidden"), (500, "Internal Server Error")],
)
def test_an_error_status_is_an_http_error_with_its_reason(status, reason):
    response = html_response("https://example.org/", status=status)

    assert gate(response) == (Diagnostic(Code.HTTP_ERROR, reason),)


def test_an_http_error_reports_when_to_retry():
    response = html_response(
        "https://example.org/", status=429, headers={"retry-after": "120"}
    )

    assert gate(response) == (
        Diagnostic(Code.HTTP_ERROR, "Too Many Requests; Retry-After: 120"),
    )


def test_a_non_standard_error_status_is_an_http_error():
    # Cloudflare's 520: the origin answered something it could not read.
    response = html_response("https://example.org/", status=520)

    assert gate(response) == (Diagnostic(Code.HTTP_ERROR, "non-standard status"),)


def test_an_aws_waf_challenge_is_a_challenge_despite_its_success_status():
    response = challenge_response("https://example.org/", "aws-waf")

    assert response.status == 202
    assert gate(response) == (
        Diagnostic(Code.CHALLENGE, "AWS WAF (x-amzn-waf-action: challenge)"),
    )


def test_a_cloudflare_challenge_is_a_challenge_and_not_an_http_error():
    response = challenge_response("https://example.org/", "cloudflare")

    assert response.status == 403
    assert gate(response) == (
        Diagnostic(Code.CHALLENGE, "Cloudflare (cf-mitigated: challenge)"),
    )


def test_a_page_behind_a_cdn_is_not_a_challenge():
    response = html_response(
        "https://example.org/", headers={"server": "cloudflare", "cf-ray": "8f1-MAD"}
    )

    assert gate(response) == ()


def test_a_pdf_is_not_processed():
    response = html_response(
        "https://example.org/manual.pdf", headers={"content-type": "application/pdf"}
    )

    assert gate(response) == (
        Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, "PDF, not processed"),
    )


@pytest.mark.parametrize(
    "content_type", ["image/png", "application/json", "text/plain"]
)
def test_a_body_that_is_not_html_is_not_processed(content_type):
    response = html_response(
        "https://example.org/x", headers={"content-type": f"{content_type}; q=1"}
    )

    assert gate(response) == (
        Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, f"{content_type}, not processed"),
    )


@pytest.mark.parametrize(
    "content_type",
    ["text/html;charset=utf-8", "Text/HTML; charset=UTF-8", "application/xhtml+xml"],
)
def test_html_and_xhtml_pass_the_gate(content_type):
    response = html_response(
        "https://example.org/", headers={"content-type": content_type}
    )

    assert gate(response) == ()


def test_a_body_without_content_type_passes_the_gate():
    # Browsers sniff it; a body that is not HTML ends in no_content later.
    response = Response(
        url="https://example.org/",
        final_url="https://example.org/",
        status=200,
        headers={},
        body=b"<p>Content</p>",
    )

    assert gate(response) == ()


def test_an_error_status_wins_over_the_content_type():
    response = html_response(
        "https://example.org/gone.pdf",
        status=404,
        headers={"content-type": "application/pdf"},
    )

    assert gate(response) == (Diagnostic(Code.HTTP_ERROR, "Not Found"),)
