"""``ChromeRenderer`` when its browser cannot start, or dies.

Apart from ``test_chrome_browser.py``, whose renderer runs for its whole module:
Playwright's synchronous API refuses a second instance in a thread while one runs.
The tests here run one renderer after another.
"""

import os
import signal
import time
from pathlib import Path

import pytest
from pytest_httpserver import HTTPServer

from webharvest.chrome import ChromeRenderer, find_chrome
from webharvest.diagnostics import Code, Diagnostic
from webharvest.render import RenderError


pytestmark = pytest.mark.integration

CHROME = find_chrome()


def test_a_browser_that_cannot_start_is_unavailable_for_every_page(tmp_path):
    missing = tmp_path / "no-chrome"
    with ChromeRenderer(str(missing), monotonic=time.monotonic) as renderer:
        errors = []
        for url in ("http://127.0.0.1:9/a", "http://127.0.0.1:9/b"):
            with pytest.raises(RenderError) as raised:
                renderer.render(url)
            errors.append(raised.value.diagnostic)

    assert errors[0] == errors[1]
    assert errors[0].code is Code.RENDER_UNAVAILABLE
    assert errors[0].detail.startswith("Chrome could not start: ")
    assert str(missing) in errors[0].detail


@pytest.mark.skipif(CHROME is None, reason="no Chrome or Chromium found")
def test_a_browser_that_died_is_a_render_error(httpserver: HTTPServer, tmp_path):
    httpserver.expect_request("/").respond_with_data(
        "<p>Text</p>", content_type="text/html"
    )
    chrome, pid_file = _chrome_that_writes_its_pid(tmp_path)
    with ChromeRenderer(str(chrome), monotonic=time.monotonic) as renderer:
        renderer.render(httpserver.url_for("/"))
        os.kill(int(pid_file.read_text()), signal.SIGKILL)

        with pytest.raises(RenderError) as raised:
            renderer.render(httpserver.url_for("/"))

    assert raised.value.diagnostic == Diagnostic(
        Code.RENDER_ERROR,
        "Browser.new_context: Target page, context or browser has been closed",
    )


def _chrome_that_writes_its_pid(directory: Path) -> tuple[Path, Path]:
    """A script that writes its PID and becomes the local Chrome, and that file."""
    pid_file = directory / "chrome.pid"
    chrome = directory / "chrome"
    chrome.write_text(f'#!/bin/sh\necho $$ > "{pid_file}"\nexec "{CHROME}" "$@"\n')
    chrome.chmod(0o755)
    return chrome, pid_file
