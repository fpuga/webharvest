"""The ``Renderer`` adapter: renders in the local Chrome, through Playwright.

This is the only module that imports Playwright (``ruff.toml``), the runtime
ADR 0002 chose.
"""

import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Self

from playwright.sync_api import (
    Browser,
    Error as PlaywrightError,
    Page,
    Playwright,
    Response as PlaywrightResponse,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import BROWSER_HEADERS, USER_AGENT
from webharvest.render import Rendered, RenderError


# The limits are fixed, out of --help; the tests shorten them.
RENDER_TIMEOUT_S = 45.0
"""Longest time from the navigation's start to the ``load`` event; start-up not counted."""
SETTLE_S = 10.0
"""Longest wait after ``load`` for the network to go idle (ADR 0002)."""
CHROME_NAMES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
)
"""The usual names of Chrome and Chromium on the ``PATH``, in the order tried."""
CHROME_APPS = (
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
)
"""Where macOS installs them, tried after the ``PATH``."""
NETWORK_ERROR = re.compile(r"net::(?P<name>ERR_[A-Z_]+)")
_FETCH_CODES = {
    "ERR_NAME_NOT_RESOLVED": Code.DNS_ERROR,
    "ERR_NAME_RESOLUTION_FAILED": Code.DNS_ERROR,
    "ERR_CONNECTION_TIMED_OUT": Code.CONNECT_TIMEOUT,
    "ERR_TIMED_OUT": Code.READ_TIMEOUT,
    "ERR_CONNECTION_REFUSED": Code.CONNECTION_ERROR,
    "ERR_CONNECTION_RESET": Code.CONNECTION_ERROR,
    "ERR_CONNECTION_CLOSED": Code.CONNECTION_ERROR,
    "ERR_CONNECTION_ABORTED": Code.CONNECTION_ERROR,
    "ERR_CONNECTION_FAILED": Code.CONNECTION_ERROR,
    "ERR_ADDRESS_UNREACHABLE": Code.CONNECTION_ERROR,
    "ERR_EMPTY_RESPONSE": Code.CONNECTION_ERROR,
    "ERR_TOO_MANY_REDIRECTS": Code.CONNECTION_ERROR,
    "ERR_INTERNET_DISCONNECTED": Code.CONNECTION_ERROR,
    "ERR_HTTP_RESPONSE_CODE_FAILURE": Code.HTTP_ERROR,
}
"""Chrome's network errors that a plain fetch reports with a code of its own."""
_TLS_PREFIXES = ("ERR_SSL_", "ERR_CERT_")


def navigation_diagnostic(message: str) -> Diagnostic:
    """The diagnostic of a navigation that failed with Playwright's ``message``.

    A Chrome network error takes the code a plain fetch would report, when one
    exists (``net::ERR_NAME_NOT_RESOLVED`` → ``dns_error``), else
    ``render_error``; the detail is the message's first line, without
    Playwright's ``Page.goto:`` prefix.
    """
    detail = message.splitlines()[0].removeprefix("Page.goto:").strip()
    error = NETWORK_ERROR.search(detail)
    if error is None:
        return Diagnostic(Code.RENDER_ERROR, detail)
    name = error.group("name")
    if name.startswith(_TLS_PREFIXES):
        return Diagnostic(Code.TLS_ERROR, detail)
    return Diagnostic(_FETCH_CODES.get(name, Code.RENDER_ERROR), detail)


def find_chrome(which: Callable[[str], str | None] = shutil.which) -> str | None:
    """The path of the local Chrome or Chromium, or ``None`` when none is found.

    The first of ``CHROME_NAMES`` on the ``PATH`` (``which``), else the first
    of ``CHROME_APPS`` that exists.
    """
    for name in CHROME_NAMES:
        if found := which(name):
            return found
    return next((str(app) for app in CHROME_APPS if app.is_file()), None)


class ChromeRenderer:
    """A ``Renderer`` over the local Chrome at ``executable``, driven by Playwright.

    Chrome starts at the first render, not before, so a harvest that renders
    nothing never starts it, and it stops at the end of the ``with`` block.
    Each page gets a fresh browser context: no cookie or storage carries over.
    A render sends the browser user agent of a fetch, not ``HeadlessChrome``.
    It waits for ``load`` up to ``timeout``, then for the network to be idle
    (no connection for 500 ms) up to ``settle`` more, within ``timeout`` as
    ``monotonic`` measures it, then stops what the page still loads and takes
    its DOM. Any failure of Chrome or Playwright is a ``RenderError``.
    """

    def __init__(
        self,
        executable: str,
        *,
        monotonic: Callable[[], float],
        timeout: float = RENDER_TIMEOUT_S,
        settle: float = SETTLE_S,
    ) -> None:
        self._executable = executable
        self._monotonic = monotonic
        self._timeout = timeout
        self._settle = settle
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._unavailable: Diagnostic | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            if self._playwright is not None:
                self._playwright.stop()
            self._browser = self._playwright = None

    def render(self, url: str) -> Rendered:
        browser = self._started()
        try:
            context = browser.new_context(
                user_agent=USER_AGENT,
                extra_http_headers={
                    "Accept-Language": BROWSER_HEADERS["Accept-Language"]
                },
            )
            try:
                return self._render(context.new_page(), url)
            finally:
                context.close()
        except PlaywrightError as error:
            # Outside the navigation, whose errors _render maps: the browser,
            # the context or the page failed (closed, crashed, navigating away).
            diagnostic = Diagnostic(Code.RENDER_ERROR, _first_line(error))
            raise RenderError(diagnostic) from error

    def _started(self) -> Browser:
        """The browser, started on the first call; a failed start fails every render."""
        if self._unavailable is not None:
            raise RenderError(self._unavailable)
        if self._browser is None:
            try:
                self._playwright = sync_playwright().start()
                self._browser = self._playwright.chromium.launch(
                    executable_path=self._executable, headless=True
                )
            except PlaywrightError as error:
                self._unavailable = Diagnostic(
                    Code.RENDER_UNAVAILABLE,
                    f"Chrome could not start: {_first_line(error)}",
                )
                raise RenderError(self._unavailable) from error
        return self._browser

    def _render(self, page: Page, url: str) -> Rendered:
        documents = _main_documents(page)
        started = self._monotonic()
        try:
            response = page.goto(url, wait_until="load", timeout=self._timeout * 1000)
        except PlaywrightError as error:
            return self._failed_navigation(error, documents)
        if response is None:
            raise RenderError(
                Diagnostic(Code.RENDER_ERROR, "the page gave no response")
            )
        remaining = self._timeout - (self._monotonic() - started)
        html, waited_for = settled_dom(page, settle=self._settle, remaining=remaining)
        return _rendered(response, html=html, waited_for=waited_for)

    def _failed_navigation(
        self, error: PlaywrightError, documents: list[PlaywrightResponse]
    ) -> Rendered:
        """Raise the ``RenderError`` of a navigation that failed with ``error``.

        Except for an error status with an empty body: Chrome refuses to show
        it, but its response holds the status, which the gate reports.
        """
        if isinstance(error, PlaywrightTimeoutError):
            detail = f"the page did not load within {self._timeout:g} s"
            raise RenderError(Diagnostic(Code.RENDER_ERROR, detail)) from error
        diagnostic = navigation_diagnostic(error.message)
        if diagnostic.code is Code.HTTP_ERROR and documents:
            return _rendered(documents[-1], html="", waited_for="an error status")
        raise RenderError(diagnostic) from error


def settled_dom(page: Page, *, settle: float, remaining: float) -> tuple[str, str]:
    """The DOM of ``page``, already loaded, once it settles, and what ended the wait.

    Waits for the network to go idle up to ``settle`` seconds, within the
    ``remaining`` ones of the render, then stops what the page still loads.
    ``corpus/capture.py`` takes the corpus' renders with it too.
    """
    waited_for = _wait_to_settle(page, min(settle, remaining))
    _stop_loading(page)
    return page.content(), waited_for


def _wait_to_settle(page: Page, limit: float) -> str:
    """Wait for the network to go idle, up to ``limit``; return what ended the wait."""
    if limit > 0:
        try:
            page.wait_for_load_state("networkidle", timeout=limit * 1000)
        except PlaywrightTimeoutError:
            pass
        else:
            return "network idle"
    return f"network still busy {max(limit, 0):g} s after load"


def _main_documents(page: Page) -> list[PlaywrightResponse]:
    """The responses of ``page``'s main documents from now on, as they arrive."""
    documents: list[PlaywrightResponse] = []

    def keep(response: PlaywrightResponse) -> None:
        if (
            response.frame == page.main_frame
            and response.request.is_navigation_request()
        ):
            documents.append(response)

    page.on("response", keep)
    return documents


def _stop_loading(page: Page) -> None:
    """Stop what ``page`` still loads, a navigation it started included, as Stop does.

    Otherwise ``page.content()`` waits for that navigation to end: 134 s for
    one to a host that does not answer (probed with Chrome 159).
    """
    session = page.context.new_cdp_session(page)
    try:
        session.send("Page.stopLoading")
    finally:
        session.detach()


def _first_line(error: PlaywrightError) -> str:
    """The first line of Playwright's message, without its call log."""
    return error.message.splitlines()[0]


def _rendered(response: PlaywrightResponse, *, html: str, waited_for: str) -> Rendered:
    return Rendered(
        final_url=response.url,
        http_status=response.status,
        headers=response.headers,
        html=html,
        waited_for=waited_for,
    )
