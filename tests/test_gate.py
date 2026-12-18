import dataclasses

import pytest

from tests.helpers import (
    challenge_response,
    html_response,
    http_response,
    text_response,
)
from webharvest.diagnostics import Code, Diagnostic
from webharvest.gate import BINARY_SNIFF_BYTES, gate


pytestmark = pytest.mark.unit


def test_an_html_page_passes_the_gate():
    assert gate(html_response("https://example.org/")) == ()


@pytest.mark.parametrize(
    ("status", "reason"),
    [(404, "Not Found"), (403, "Forbidden"), (500, "Internal Server Error")],
)
def test_an_error_status_is_an_http_error_with_its_reason(status: int, reason: str):
    response = html_response("https://example.org/", status=status)

    assert gate(response) == (Diagnostic(Code.HTTP_ERROR, reason),)


def test_an_http_error_reports_when_to_retry():
    response = html_response(
        "https://example.org/", status=429, headers={"retry-after": "120"}
    )

    assert gate(response) == (
        Diagnostic(Code.HTTP_ERROR, "Too Many Requests; Retry-After: 120"),
    )


def test_an_http_error_after_a_retry_says_so():
    response = dataclasses.replace(
        html_response(
            "https://example.org/", status=429, headers={"retry-after": "20"}
        ),
        retried_after=20,
    )

    assert gate(response) == (
        Diagnostic(
            Code.HTTP_ERROR,
            "Too Many Requests; Retry-After: 20; retried once after 20 s",
        ),
    )


def test_a_challenge_after_a_retry_says_so():
    response = dataclasses.replace(
        challenge_response("https://example.org/", "cloudflare"), retried_after=5
    )

    assert gate(response) == (
        Diagnostic(
            Code.CHALLENGE,
            "Cloudflare (cf-mitigated: challenge); retried once after 5 s",
        ),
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
    "content_type", ["image/png", "application/json", "text/x-rst", "text/csv"]
)
def test_a_body_that_is_neither_html_nor_text_is_not_processed(content_type: str):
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
def test_html_and_xhtml_pass_the_gate(content_type: str):
    response = html_response(
        "https://example.org/", headers={"content-type": content_type}
    )

    assert gate(response) == ()


def test_a_body_without_content_type_passes_the_gate():
    # Browsers sniff it; a body that is not HTML ends in no_content later.
    response = http_response("https://example.org/", b"<p>Content</p>")

    assert gate(response) == ()


def test_an_error_status_wins_over_the_content_type():
    response = html_response(
        "https://example.org/gone.pdf",
        status=404,
        headers={"content-type": "application/pdf"},
    )

    assert gate(response) == (Diagnostic(Code.HTTP_ERROR, "Not Found"),)


@pytest.mark.parametrize("headers", [{"content-type": "application/octet-stream"}, {}])
def test_a_pdf_is_recognised_by_its_signature_when_its_type_does_not_say(
    headers: dict[str, str],
):
    response = http_response(
        "https://bucket.example/manual",
        b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj",
        headers=headers,
    )

    assert gate(response) == (
        Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, "PDF, not processed"),
    )


class TestTextPages:
    @pytest.mark.parametrize(
        "content_type",
        [
            "text/plain; charset=utf-8",
            "text/markdown; charset=utf-8",
            "text/x-markdown",
            "Text/Plain",
        ],
    )
    def test_plain_text_and_markdown_pass_the_gate(self, content_type: str):
        response = text_response(
            "https://example.org/llms.txt", b"# Docs\n", content_type=content_type
        )

        assert gate(response) == ()

    def test_a_text_body_with_a_nul_byte_is_binary(self):
        # An old server's DefaultType text/plain on a file it cannot type.
        response = text_response(
            "https://example.org/download",
            b"\x7fELF\x02\x01\x01\x00\x00\x00",
            content_type="text/plain",
        )

        assert gate(response) == (
            Diagnostic(
                Code.UNSUPPORTED_CONTENT_TYPE, "text/plain, binary body, not processed"
            ),
        )

    def test_a_nul_byte_past_the_first_bytes_is_not_looked_for(self):
        body = b"a" * BINARY_SNIFF_BYTES + b"\x00"
        response = text_response(
            "https://example.org/x.txt", body, content_type="text/plain"
        )

        assert gate(response) == ()

    @pytest.mark.parametrize(
        ("bom", "codec"), [(b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")]
    )
    def test_utf16_text_with_its_byte_order_mark_is_not_binary(self, bom, codec):
        response = text_response(
            "https://example.org/notes.txt",
            bom + "# Notes\n".encode(codec),
            content_type="text/plain",
        )

        assert gate(response) == ()

    def test_text_with_a_utf8_byte_order_mark_is_not_binary(self):
        response = text_response(
            "https://example.org/notes.txt",
            b"\xef\xbb\xbf# Notes\n\x00",
            content_type="text/plain",
        )

        assert gate(response) == ()

    @pytest.mark.parametrize(
        ("charset", "codec"),
        [
            ("utf-16", "utf-16-le"),
            ("UTF-16LE", "utf-16-le"),
            ("utf-16be", "utf-16-be"),
            ("unicode", "utf-16-le"),
        ],
    )
    def test_text_declared_utf16_without_a_byte_order_mark_is_not_binary(
        self, charset, codec
    ):
        response = text_response(
            "https://example.org/notes.txt",
            "# Notes\n".encode(codec),
            content_type=f"text/plain; charset={charset}",
        )

        assert gate(response) == ()

    def test_a_nul_byte_is_binary_whatever_other_charset_is_declared(self):
        response = text_response(
            "https://example.org/download",
            b"\x7fELF\x02\x01\x01\x00",
            content_type="text/plain; charset=windows-1252",
        )

        assert gate(response) == (
            Diagnostic(
                Code.UNSUPPORTED_CONTENT_TYPE, "text/plain, binary body, not processed"
            ),
        )

    def test_a_pdf_served_as_text_is_still_a_pdf(self):
        response = text_response(
            "https://example.org/manual",
            b"%PDF-1.7\n\x00\x00",
            content_type="text/plain",
        )

        assert gate(response) == (
            Diagnostic(Code.UNSUPPORTED_CONTENT_TYPE, "PDF, not processed"),
        )

    def test_an_html_body_with_a_nul_byte_is_not_judged_binary(self):
        # Only text-typed bodies are checked: HTML goes to the parser as before.
        response = html_response("https://example.org/", "<p>a\x00b</p>")

        assert gate(response) == ()
