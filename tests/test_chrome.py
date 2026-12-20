import pytest

from webharvest.chrome import find_chrome, navigation_diagnostic
from webharvest.diagnostics import Code, Diagnostic


pytestmark = pytest.mark.unit

URL = "https://example.com/"


def playwright_message(error: str) -> str:
    """A navigation error as Playwright 1.66 words it, its call log included."""
    return f'Page.goto: net::{error} at {URL}\nCall log:\n  - navigating to "{URL}"'


class TestNavigationDiagnostic:
    @pytest.mark.parametrize(
        ("error", "code"),
        [
            ("ERR_NAME_NOT_RESOLVED", Code.DNS_ERROR),
            ("ERR_NAME_RESOLUTION_FAILED", Code.DNS_ERROR),
            ("ERR_CONNECTION_TIMED_OUT", Code.CONNECT_TIMEOUT),
            ("ERR_TIMED_OUT", Code.READ_TIMEOUT),
            ("ERR_CONNECTION_REFUSED", Code.CONNECTION_ERROR),
            ("ERR_CONNECTION_RESET", Code.CONNECTION_ERROR),
            ("ERR_CONNECTION_CLOSED", Code.CONNECTION_ERROR),
            ("ERR_EMPTY_RESPONSE", Code.CONNECTION_ERROR),
            ("ERR_TOO_MANY_REDIRECTS", Code.CONNECTION_ERROR),
            ("ERR_ADDRESS_UNREACHABLE", Code.CONNECTION_ERROR),
            ("ERR_SSL_PROTOCOL_ERROR", Code.TLS_ERROR),
            ("ERR_CERT_AUTHORITY_INVALID", Code.TLS_ERROR),
            ("ERR_HTTP_RESPONSE_CODE_FAILURE", Code.HTTP_ERROR),
        ],
    )
    def test_a_network_error_takes_the_fetch_code(self, error, code):
        assert navigation_diagnostic(playwright_message(error)) == Diagnostic(
            code, f"net::{error} at {URL}"
        )

    def test_another_network_error_is_a_render_error(self):
        assert navigation_diagnostic(playwright_message("ERR_ABORTED")) == Diagnostic(
            Code.RENDER_ERROR, f"net::ERR_ABORTED at {URL}"
        )

    def test_an_error_without_a_network_code_is_a_render_error(self):
        message = (
            "Page.goto: Target page, context or browser has been closed\nCall log:"
        )

        assert navigation_diagnostic(message) == Diagnostic(
            Code.RENDER_ERROR, "Target page, context or browser has been closed"
        )


class TestFindChrome:
    def test_the_first_name_on_the_path(self):
        found = {"chromium": "/usr/bin/chromium", "chrome": "/opt/chrome"}

        assert find_chrome(which=found.get) == "/usr/bin/chromium"

    def test_google_chrome_comes_first(self):
        assert find_chrome(which=lambda name: f"/bin/{name}") == "/bin/google-chrome"

    def test_none_when_no_browser_is_found(self, monkeypatch):
        monkeypatch.setattr("webharvest.chrome.CHROME_APPS", ())

        assert find_chrome(which=lambda _name: None) is None
