import json
import signal
import tomllib
from pathlib import Path

import pytest
from pytest_httpserver import HTTPServer

from webharvest import cli
from webharvest.diagnostics import Code
from webharvest.exit_code import ExitCode
from webharvest.harvest import harvest
from webharvest.output import SLUG_MAX_CHARS
from webharvest.prepass import NO, YES


pytestmark = pytest.mark.cli

PYPROJECT = Path(__file__).parents[1] / "pyproject.toml"
SKILL = Path(__file__).parents[1] / "skills" / "webharvest" / "SKILL.md"
PAGE = "<html><body><main><h1>Intro</h1><p>Hello.</p></main></body></html>"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.delenv("WEBHARVEST_LOG_LEVEL", raising=False)
    monkeypatch.delenv("WEBHARVEST_DOWNLOAD_IMAGES", raising=False)


@pytest.fixture(autouse=True)
def waits(monkeypatch) -> list[float]:
    """The waits between requests, recorded instead of slept."""
    recorded: list[float] = []
    monkeypatch.setattr(cli, "sleep", recorded.append)
    return recorded


@pytest.fixture(autouse=True)
def no_robots_txt(httpserver: HTTPServer) -> None:
    """The local server's ``robots.txt`` answers 404.

    A test that needs one serves it with ``expect_oneshot_request``, whose
    handlers pytest-httpserver tries before this permanent one.
    """
    httpserver.expect_request("/robots.txt").respond_with_data("", status=404)


@pytest.fixture
def site(httpserver: HTTPServer) -> HTTPServer:
    """A local site with an HTML page at ``/intro`` and a 404 at ``/missing``."""
    httpserver.expect_request("/intro").respond_with_data(
        PAGE, content_type="text/html; charset=utf-8"
    )
    httpserver.expect_request("/missing").respond_with_data(
        "<h1>Not Found</h1>", status=404, content_type="text/html"
    )
    return httpserver


def page(out_dir: Path, *urls: str, options: tuple[str, ...] = ()) -> int:
    return cli.main(["page", *options, *urls, "--out-dir", str(out_dir)])


def manifest(out_dir: Path) -> dict:
    return json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))


def test_version_prints_the_pyproject_version(capsys):
    expected = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"][
        "version"
    ]
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == f"webharvest {expected}\n"


class TestPage:
    def test_harvests_the_page_and_prints_the_summary(self, site, tmp_path, capsys):
        url = site.url_for("/intro")

        assert page(tmp_path, url) == ExitCode.SUCCESS

        [record] = manifest(tmp_path)["pages"]
        assert record["outcome"] == "harvested"
        assert (
            (tmp_path / record["file"])
            .read_text(encoding="utf-8")
            .endswith("# Intro\n\nHello.\n")
        )
        assert capsys.readouterr().out.splitlines() == [
            f"harvested  {record['file']}  {url}",
            f"1 harvested, 0 failed, 0 skipped. Manifest: {tmp_path / 'manifest.json'}",
        ]

    def test_a_page_robots_txt_disallows_is_skipped(self, site, tmp_path, capsys):
        site.expect_oneshot_request("/robots.txt").respond_with_data(
            "User-agent: *\nDisallow: /intro\n", content_type="text/plain"
        )
        url = site.url_for("/intro")

        assert page(tmp_path, url) == ExitCode.BUSINESS_ERROR

        assert capsys.readouterr().out.splitlines()[0] == (
            f"skipped    {url}  robots_disallowed (disallowed by"
            f" {site.url_for('/robots.txt')})"
        )
        assert requested(site) == ["/robots.txt"]

    def test_requests_to_one_host_wait_their_turn(self, site, tmp_path, waits):
        page(tmp_path, site.url_for("/intro"))

        assert requested(site) == ["/robots.txt", "/intro"]
        assert len(waits) == 1
        assert 0 < waits[0] <= 1

    def test_links_are_absolute_on_the_url_after_redirects(self, httpserver, tmp_path):
        httpserver.expect_request("/old").respond_with_data(
            "", status=301, headers={"Location": "/docs/intro"}
        )
        httpserver.expect_request("/docs/intro").respond_with_data(
            '<main><p><a href="setup">Setup</a></p></main>',
            content_type="text/html; charset=utf-8",
        )

        page(tmp_path, httpserver.url_for("/old"))

        [record] = manifest(tmp_path)["pages"]
        text = (tmp_path / record["file"]).read_text(encoding="utf-8")
        assert text.endswith(f"\n[Setup]({httpserver.url_for('/docs/setup')})\n")

    def test_exits_1_when_no_page_is_harvested(self, site, tmp_path, capsys):
        url = site.url_for("/missing")

        assert page(tmp_path, url) == ExitCode.BUSINESS_ERROR

        out = capsys.readouterr().out
        assert f"failed     {url}  http_error (Not Found)" in out

    def test_exits_3_when_a_requested_url_is_not_harvested(self, site, tmp_path):
        urls = (site.url_for("/intro"), site.url_for("/missing"))

        assert page(tmp_path, *urls) == ExitCode.PARTIAL

    def test_a_network_failure_is_a_failed_page(self, tmp_path, capsys):
        url = "http://webharvest-test.invalid/"

        assert page(tmp_path, url) == ExitCode.BUSINESS_ERROR

        assert capsys.readouterr().out.startswith(f"failed     {url}  dns_error (")

    def test_an_invalid_url_exits_2_before_any_work(self, site, tmp_path, capsys):
        out_dir = tmp_path / "out"

        code = page(out_dir, site.url_for("/intro"), "ftp://example.com/file")

        assert code == ExitCode.ANOMALY
        assert capsys.readouterr().err == (
            "webharvest: error: invalid URL 'ftp://example.com/file':"
            " not an http or https URL\n"
        )
        assert not out_dir.exists()
        assert site.log == []

    def test_an_output_directory_that_cannot_be_created_exits_2(
        self, site, tmp_path, capsys
    ):
        (tmp_path / "file").write_text("", encoding="utf-8")

        code = page(tmp_path / "file" / "out", site.url_for("/intro"))

        assert code == ExitCode.ANOMALY
        assert capsys.readouterr().err.startswith("webharvest: error: cannot create ")
        assert site.log == []

    def test_an_interruption_exits_2_and_points_to_the_manifest(
        self, site, tmp_path, capsys, monkeypatch
    ):
        def interrupted_after_the_first_manifest(request, **adapters):
            harvest(request, **adapters)
            raise KeyboardInterrupt

        monkeypatch.setattr(cli, "harvest", interrupted_after_the_first_manifest)

        assert page(tmp_path, site.url_for("/intro")) == ExitCode.ANOMALY

        assert capsys.readouterr().err == (
            f"webharvest: error: interrupted; {tmp_path / 'manifest.json'}"
            " holds the pages done\n"
        )

    def test_sigterm_is_handled_only_while_harvesting(self, site, tmp_path):
        before = signal.getsignal(signal.SIGTERM)

        page(tmp_path, site.url_for("/intro"))

        assert signal.getsignal(signal.SIGTERM) is before

    def test_an_interruption_before_the_manifest_says_so(
        self, tmp_path, capsys, monkeypatch
    ):
        def interrupted(*_args: object, **_kwargs: object) -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr(cli, "harvest", interrupted)

        assert page(tmp_path, "https://example.com/") == ExitCode.ANOMALY

        assert capsys.readouterr().err == (
            "webharvest: error: interrupted before any page was harvested\n"
        )

    def test_an_internal_error_exits_2_with_its_traceback(
        self, tmp_path, capsys, monkeypatch
    ):
        def broken(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError("a bug")

        monkeypatch.setattr(cli, "harvest", broken)

        assert page(tmp_path, "https://example.com/") == ExitCode.ANOMALY

        err = capsys.readouterr().err
        assert err.startswith("Traceback (most recent call last):")
        assert err.endswith(
            "RuntimeError: a bug\n"
            "webharvest: error: internal error, a bug in webharvest: a bug\n"
        )

    @pytest.mark.parametrize(
        "argv",
        [[], ["page", "https://example.com/"], ["page", "--out-dir", "out"]],
        ids=["no command", "no --out-dir", "no URL"],
    )
    def test_missing_arguments_are_usage_errors(self, argv, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.main(argv)

        assert exc.value.code == ExitCode.ANOMALY
        assert "error:" in capsys.readouterr().err


class TestLogLevel:
    def test_the_flag_shows_debug_logs_on_stderr(self, site, tmp_path, capsys):
        options = ("--log-level", "debug")

        assert page(tmp_path, site.url_for("/intro"), options=options) == 0

        assert capsys.readouterr().err.startswith("webharvest: debug: ")

    def test_the_env_var_shows_debug_logs_on_stderr(
        self, site, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("WEBHARVEST_LOG_LEVEL", "debug")

        assert page(tmp_path, site.url_for("/intro")) == 0

        assert capsys.readouterr().err.startswith("webharvest: debug: ")

    def test_the_default_keeps_stderr_quiet(self, site, tmp_path, capsys):
        assert page(tmp_path, site.url_for("/intro")) == 0

        assert capsys.readouterr().err == ""

    def test_an_invalid_env_var_is_a_configuration_error(
        self, site, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("WEBHARVEST_LOG_LEVEL", "loud")

        assert page(tmp_path, site.url_for("/intro")) == 2

        assert capsys.readouterr().err == (
            "webharvest: error: invalid WEBHARVEST_LOG_LEVEL 'loud':"
            " expected one of debug, info, warning, error\n"
        )
        assert site.log == []


PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def illustrated(httpserver: HTTPServer) -> HTTPServer:
    """A local site with a page at ``/post`` whose image is ``/diagram.png``."""
    httpserver.expect_request("/post").respond_with_data(
        '<main><p>Text.</p><p><img src="/diagram.png" alt="Diagram"></p></main>',
        content_type="text/html; charset=utf-8",
    )
    httpserver.expect_request("/diagram.png").respond_with_data(
        PNG, content_type="image/png"
    )
    return httpserver


def downloaded(out_dir: Path) -> list[str]:
    images = out_dir / "localhost-post.images"
    return sorted(path.name for path in images.iterdir()) if images.is_dir() else []


def requested(server: HTTPServer) -> list[str]:
    return [request.path for request, _ in server.log]


class TestDownloadImages:
    def test_web_images_are_not_downloaded_by_default(self, illustrated, tmp_path):
        assert page(tmp_path, illustrated.url_for("/post")) == ExitCode.SUCCESS

        assert requested(illustrated) == ["/robots.txt", "/post"]
        assert downloaded(tmp_path) == []

    def test_the_flag_downloads_them(self, illustrated, tmp_path):
        options = ("--download-images",)

        assert page(tmp_path, illustrated.url_for("/post"), options=options) == 0

        assert requested(illustrated) == ["/robots.txt", "/post", "/diagram.png"]
        assert downloaded(tmp_path) == ["01-diagram.png"]

    def test_the_env_var_downloads_them(self, illustrated, tmp_path, monkeypatch):
        monkeypatch.setenv("WEBHARVEST_DOWNLOAD_IMAGES", "1")

        assert page(tmp_path, illustrated.url_for("/post")) == 0

        assert downloaded(tmp_path) == ["01-diagram.png"]

    def test_the_negative_flag_beats_the_env_var(
        self, illustrated, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("WEBHARVEST_DOWNLOAD_IMAGES", "true")
        options = ("--no-download-images",)

        assert page(tmp_path, illustrated.url_for("/post"), options=options) == 0

        assert downloaded(tmp_path) == []

    def test_an_invalid_env_var_is_a_configuration_error(
        self, illustrated, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("WEBHARVEST_DOWNLOAD_IMAGES", "maybe")

        assert page(tmp_path, illustrated.url_for("/post")) == ExitCode.ANOMALY

        assert "invalid WEBHARVEST_DOWNLOAD_IMAGES 'maybe'" in capsys.readouterr().err
        assert illustrated.log == []


def _help(capsys, *command: str) -> str:
    with pytest.raises(SystemExit) as exc:
        cli.main([*command, "--help"])
    assert exc.value.code == 0
    return capsys.readouterr().out


class TestHelp:
    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_configuration_precedence(self, capsys, command):
        out = _help(capsys, *command)
        assert "flag > WEBHARVEST_* environment variable > default" in out
        assert "--log-level LEVEL" in out
        assert "WEBHARVEST_LOG_LEVEL" in out
        assert "default: warning" in out
        assert "--[no-]download-images" in out
        assert "WEBHARVEST_DOWNLOAD_IMAGES" in out
        assert "default: off" in out
        assert "at info show each wait between requests" in " ".join(out.split())

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_every_exit_code(self, capsys, command):
        exit_codes = _help(capsys, *command).split("exit codes:")[1]
        for code in ExitCode:
            assert f"  {code.value}  " in exit_codes, code.name

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_diagnostics_page_reports(self, capsys, command):
        diagnostics = _help(capsys, *command).split("\ndiagnostics (")[1]
        for code in (
            "dns_error",
            "connect_timeout",
            "read_timeout",
            "connection_error",
            "tls_error",
            "http_error",
            "challenge",
            "no_content",
            "robots_disallowed",
            "unsupported_content_type",
            "image_download_failed",
            "suspected_loss",
        ):
            assert f"  {code}  " in diagnostics, code

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_checks_of_a_suspected_loss(self, capsys, command):
        diagnostics = " ".join(
            _help(capsys, *command).split("\ndiagnostics (")[1].split()
        )
        loss = diagnostics.split("suspected_loss ")[1].split("exit codes:")[0]
        assert "failed checks" in loss
        for name in ("text coverage", "h1-h6", "li", "img", "tr", "pre", "→"):
            assert name in loss, name

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_retry_and_robots_txt_failures(self, capsys, command):
        diagnostics = " ".join(
            _help(capsys, *command).split("\ndiagnostics (")[1].split()
        )
        assert 'the detail ends "; retried once after <N> s"' in diagnostics
        assert 'the detail starting "robots.txt: "' in diagnostics

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_output_directory(self, capsys, command):
        out = _help(capsys, *command)
        for name in ("manifest.json", "<slug>.md", "final_url", "fetched_at"):
            assert name in out, name

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_images_folder(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        images = out.split("output, in --out-dir DIR:")[1].split("<slug>.images/ ")[1]
        for fact in (
            "NN-<basename>",
            "data:",
            "cannot be decoded keeps only its header",
            "--download-images",
            "title",
        ):
            assert fact in images, fact

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_lists_the_frontmatter_fields_in_order(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        fields = out.split("Frontmatter fields, in order: ")[1]
        names = (
            "url, final_url, http_status, fetched_at",
            "title, author, date_published, date_modified",
            "language, extractor",
            "diagnostics",
            "webharvest_version.",
        )
        positions = [fields.find(name) for name in names]
        assert -1 not in positions, dict(zip(names, positions, strict=True))
        assert positions == sorted(positions)

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_date_format(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        assert (
            "date_published, date_modified (ISO 8601: a date-time with its offset"
            " when the page gives one, else YYYY-MM-DD)"
        ) in out

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_text_pages(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        for fact in (
            "text/plain, text/markdown and text/x-markdown",
            "kept as served",
            "relative to final_url",
            "--download-images does not apply to text pages",
            "passthrough(<type>)",
            "binary body, not processed",
        ):
            assert fact in out, fact

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_length_of_a_slug(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        assert f"cut to {SLUG_MAX_CHARS} characters" in out

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_an_output_directory_that_holds_files(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        assert (
            "DIR may already hold files: manifest.json lists only this run's pages,"
            " a page's files replace those of the same name, and other files are"
            " kept."
        ) in out

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_the_check_marks(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        assert (
            "an empty table cell or icon whose class reads as a check mark or a"
            f" cross is written as {YES} or {NO}"
        ) in out

    @pytest.mark.parametrize("command", [(), ("page",)])
    def test_documents_a_heading_title_as_written(self, capsys, command):
        out = " ".join(_help(capsys, *command).split())
        assert "its text as written, Markdown included" in out


def _documented_codes(capsys) -> set[Code]:
    """The diagnostic codes ``page --help`` lists in its diagnostics table."""
    table = _help(capsys, "page").split("\ndiagnostics (")[1].split("exit codes:")[0]
    codes = {code for code in Code if f"  {code}  " in table}
    assert codes, "no diagnostics table in page --help"
    return codes


class TestSkill:
    """The shipped skill says what to do with each diagnostic ``page`` reports."""

    def test_names_every_diagnostic_the_help_documents(self, capsys):
        documented = _documented_codes(capsys)
        skill = SKILL.read_text(encoding="utf-8")
        for code in documented:
            assert f"`{code}`" in skill, code

    def test_names_no_diagnostic_the_help_does_not_document(self, capsys):
        undocumented = set(Code) - _documented_codes(capsys)
        skill = SKILL.read_text(encoding="utf-8")
        for code in undocumented:
            assert f"`{code}`" not in skill, code
