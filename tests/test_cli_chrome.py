"""``webharvest page`` rendering a page in the local Chrome.

``integration``, not ``cli``: it drives the local Chrome, and skips itself
where none is found (``docs/contributors/testing.md``).
"""

import json

import pytest
from pytest_httpserver import HTTPServer

from tests.helpers import SCRIPTED_PAGE
from webharvest import cli
from webharvest.chrome import find_chrome
from webharvest.exit_code import ExitCode


CHROME = find_chrome()
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(CHROME is None, reason="no Chrome or Chromium found"),
]


def test_auto_renders_a_page_that_needs_javascript_in_the_configured_chrome(
    httpserver: HTTPServer, tmp_path, monkeypatch
):
    monkeypatch.setenv("WEBHARVEST_RENDER", "auto")
    monkeypatch.setenv("WEBHARVEST_CHROME", str(CHROME))
    monkeypatch.setattr(cli, "sleep", lambda _seconds: None)
    httpserver.expect_request("/robots.txt").respond_with_data("", status=404)
    httpserver.expect_request("/app").respond_with_data(
        SCRIPTED_PAGE, content_type="text/html; charset=utf-8"
    )

    out = tmp_path / "out"
    exit_code = cli.main(["page", httpserver.url_for("/app"), "--out-dir", str(out)])

    assert exit_code == ExitCode.SUCCESS
    [record] = json.loads((out / "manifest.json").read_text(encoding="utf-8"))["pages"]
    assert [each["code"] for each in record["diagnostics"]] == ["rendered"]
    assert "Team: 99 USD." in (out / record["file"]).read_text(encoding="utf-8")
