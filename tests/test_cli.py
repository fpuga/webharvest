import json
import signal
import tomllib
from pathlib import Path

import pytest
from pytest_httpserver import HTTPServer

from tests.helpers import SCRIPTED_PAGE
from webharvest import cli, wayback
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
    """No WEBHARVEST_* variable, but WEBHARVEST_RENDER=never.

    The short pages of these tests would fire an escalation signal and start
    Chrome; the render's tests set the variable or pass --render.
    """
    monkeypatch.delenv("WEBHARVEST_LOG_LEVEL", raising=False)
    monkeypatch.delenv("WEBHARVEST_DOWNLOAD_IMAGES", raising=False)
    monkeypatch.delenv("WEBHARVEST_CHROME", raising=False)
    monkeypatch.delenv("WEBHARVEST_WAYBACK", raising=False)
    monkeypatch.setenv("WEBHARVEST_RENDER", "never")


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

    def test_an_output_directory_that_is_a_file_exits_2(self, site, tmp_path, capsys):
        out = tmp_path / "out"
        out.write_text("mine", encoding="utf-8")

        assert page(out, site.url_for("/intro")) == ExitCode.ANOMALY

        assert capsys.readouterr().err == (
            f"webharvest: error: {out} is not a directory\n"
        )
        assert site.log == []

    def test_an_output_directory_that_holds_files_exits_2(self, site, tmp_path, capsys):
        (tmp_path / "notes.md").write_text("mine", encoding="utf-8")

        code = page(tmp_path, site.url_for("/intro"))

        assert code == ExitCode.ANOMALY
        assert capsys.readouterr().err == (
            f"webharvest: error: {tmp_path} is not empty:"
            " harvest into a new or empty directory\n"
        )
        assert site.log == []
        assert (tmp_path / "notes.md").read_text(encoding="utf-8") == "mine"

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


@pytest.fixture
def spa(httpserver: HTTPServer) -> HTTPServer:
    """A local site whose page at ``/app`` writes its content with JavaScript."""
    httpserver.expect_request("/app").respond_with_data(
        SCRIPTED_PAGE, content_type="text/html; charset=utf-8"
    )
    return httpserver


@pytest.fixture
def no_chrome(monkeypatch, tmp_path_factory) -> None:
    """A PATH without Chrome, on a system without a macOS app for it."""
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("empty-path")))
    monkeypatch.setattr("webharvest.chrome.CHROME_APPS", ())


class TestRender:
    @pytest.mark.usefixtures("no_chrome")
    def test_always_without_chrome_exits_before_any_request(
        self, spa, tmp_path, capsys
    ):
        options = ("--render", "always")

        assert page(tmp_path, spa.url_for("/app"), options=options) == ExitCode.ANOMALY

        assert capsys.readouterr().err == (
            "webharvest: error: --render always needs Chrome or Chromium, and none"
            " was found; set WEBHARVEST_CHROME to its path\n"
        )
        assert spa.log == []

    @pytest.mark.usefixtures("no_chrome")
    def test_auto_without_chrome_keeps_the_static_page(
        self, spa, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("WEBHARVEST_RENDER", "auto")

        assert page(tmp_path, spa.url_for("/app")) == ExitCode.BUSINESS_ERROR

        codes = [each["code"] for each in manifest(tmp_path)["pages"][0]["diagnostics"]]
        assert codes == ["render_unavailable", "no_content"]

    def test_a_chrome_path_that_is_not_a_file_is_a_configuration_error(
        self, spa, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("WEBHARVEST_RENDER", "auto")
        monkeypatch.setenv("WEBHARVEST_CHROME", str(tmp_path / "chrome"))

        assert page(tmp_path, spa.url_for("/app")) == ExitCode.ANOMALY

        assert capsys.readouterr().err == (
            f"webharvest: error: invalid WEBHARVEST_CHROME '{tmp_path / 'chrome'}':"
            " not a file\n"
        )
        assert spa.log == []

    def test_never_does_not_check_the_chrome_path(self, site, tmp_path, monkeypatch):
        monkeypatch.setenv("WEBHARVEST_CHROME", str(tmp_path / "chrome"))

        assert page(tmp_path, site.url_for("/intro")) == ExitCode.SUCCESS

    def test_an_invalid_env_var_is_a_configuration_error(
        self, spa, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("WEBHARVEST_RENDER", "sometimes")

        assert page(tmp_path, spa.url_for("/app")) == ExitCode.ANOMALY

        assert "invalid WEBHARVEST_RENDER 'sometimes'" in capsys.readouterr().err


@pytest.fixture
def archive(site: HTTPServer, monkeypatch) -> HTTPServer:
    """``site``, which also answers 404 to Wayback lookups, made locally instead."""
    monkeypatch.setattr(wayback, "AVAILABILITY_API", site.url_for("/wayback/available"))
    site.expect_request("/wayback/available").respond_with_data("", status=404)
    return site


def wayback_codes(out_dir: Path) -> list[list[str]]:
    return [
        [diagnostic["code"] for diagnostic in record["diagnostics"]]
        for record in manifest(out_dir)["pages"]
    ]


LOOKUP_FAILED = ["http_error", "wayback_unavailable"]


class TestWayback:
    def test_a_failed_page_is_not_looked_up_by_default(self, archive, tmp_path):
        page(tmp_path, archive.url_for("/missing"))

        assert wayback_codes(tmp_path) == [["http_error"]]
        assert requested(archive) == ["/robots.txt", "/missing"]

    def test_the_flag_looks_a_failed_page_up(self, archive, tmp_path):
        page(tmp_path, archive.url_for("/missing"), options=("--wayback",))

        assert wayback_codes(tmp_path) == [LOOKUP_FAILED]
        assert requested(archive)[-1] == "/wayback/available"

    def test_the_env_var_looks_a_failed_page_up(self, archive, tmp_path, monkeypatch):
        monkeypatch.setenv("WEBHARVEST_WAYBACK", "yes")

        page(tmp_path, archive.url_for("/missing"))

        assert wayback_codes(tmp_path) == [LOOKUP_FAILED]

    def test_the_negative_flag_beats_the_env_var(self, archive, tmp_path, monkeypatch):
        monkeypatch.setenv("WEBHARVEST_WAYBACK", "yes")

        page(tmp_path, archive.url_for("/missing"), options=("--no-wayback",))

        assert wayback_codes(tmp_path) == [["http_error"]]

    def test_an_invalid_env_var_is_a_configuration_error(
        self, archive, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.setenv("WEBHARVEST_WAYBACK", "maybe")

        assert page(tmp_path, archive.url_for("/missing")) == ExitCode.ANOMALY

        assert "invalid WEBHARVEST_WAYBACK 'maybe'" in capsys.readouterr().err
        assert archive.log == []


def crawl(out_dir: Path, url: str, options: tuple[str, ...] = ()) -> int:
    return cli.main(["crawl", *options, url, "--out-dir", str(out_dir)])


@pytest.fixture
def docs(httpserver: HTTPServer) -> HTTPServer:
    """A local site with a tree under ``/docs/``, no sitemap and a page outside it."""
    httpserver.expect_request("/sitemap.xml").respond_with_data("", status=404)
    httpserver.expect_request("/docs/").respond_with_data(
        "<html><body><main><h1>Docs</h1><a href='intro'>Intro</a>"
        "<a href='/blog/'>Blog</a></main></body></html>",
        content_type="text/html; charset=utf-8",
    )
    httpserver.expect_request("/docs/intro").respond_with_data(
        PAGE, content_type="text/html; charset=utf-8"
    )
    return httpserver


class TestCrawl:
    def test_harvests_the_seed_and_the_pages_in_its_scope(self, docs, tmp_path, capsys):
        seed = docs.url_for("/docs/")

        assert crawl(tmp_path, seed) == ExitCode.SUCCESS

        records = manifest(tmp_path)["pages"]
        assert [(each["url"], each["origin"]) for each in records] == [
            (seed, "requested"),
            (docs.url_for("/docs/intro"), "link"),
        ]
        assert manifest(tmp_path)["run"]["command"] == "crawl"
        assert "2 harvested, 0 failed, 0 skipped." in capsys.readouterr().out

    def test_an_output_directory_that_holds_a_hidden_file_exits_2(
        self, docs, tmp_path, capsys
    ):
        (tmp_path / ".notes").write_text("mine", encoding="utf-8")

        assert crawl(tmp_path, docs.url_for("/docs/")) == ExitCode.ANOMALY

        assert capsys.readouterr().err == (
            f"webharvest: error: {tmp_path} is not empty:"
            " harvest into a new or empty directory\n"
        )
        assert docs.log == []
        assert [path.name for path in tmp_path.iterdir()] == [".notes"]

    def test_max_pages_skips_the_rest(self, docs, tmp_path):
        assert crawl(tmp_path, docs.url_for("/docs/"), ("--max-pages", "1")) == (
            ExitCode.SUCCESS
        )

        assert manifest(tmp_path)["pages"][1]["diagnostics"][0]["code"] == (
            "max_pages_reached"
        )

    def test_a_prefix_sets_the_scope(self, docs, tmp_path):
        docs.expect_request("/blog/").respond_with_data(
            PAGE, content_type="text/html; charset=utf-8"
        )
        prefix = docs.url_for("/blog/")

        assert crawl(tmp_path, docs.url_for("/docs/"), ("--prefix", prefix)) == (
            ExitCode.SUCCESS
        )

        assert [each["url"] for each in manifest(tmp_path)["pages"]] == [
            docs.url_for("/docs/"),
            prefix,
        ]

    def test_a_discovered_url_that_fails_exits_3(self, docs, tmp_path):
        docs.expect_oneshot_request("/docs/intro").respond_with_data("", status=404)

        assert crawl(tmp_path, docs.url_for("/docs/")) == ExitCode.PARTIAL

    @pytest.mark.parametrize(
        "case",
        [
            (("--prefix", "example.com/docs"), "invalid --prefix 'example.com/docs'"),
            (("--max-pages", "0"), "--max-pages must be 1 or more, not 0"),
        ],
    )
    def test_an_invalid_option_exits_2_before_any_request(
        self, httpserver, tmp_path, capsys, case
    ):
        options, message = case
        assert crawl(tmp_path, httpserver.url_for("/docs/"), options) == (
            ExitCode.ANOMALY
        )

        assert message in capsys.readouterr().err
        assert httpserver.log == []

    @pytest.mark.parametrize(
        "argv",
        [
            ["crawl", "https://a.org/", "https://b.org/", "--out-dir", "x"],
            ["crawl", "https://a.org/", "--max-pages", "many", "--out-dir", "x"],
        ],
        ids=["two seeds", "a max-pages that is no number"],
    )
    def test_misuse_is_a_usage_error(self, argv, capsys):
        with pytest.raises(SystemExit) as exc:
            cli.main(argv)

        assert exc.value.code == ExitCode.ANOMALY
        assert "usage: webharvest" in capsys.readouterr().err


# The line cap of each command's --help at 80 columns; the rule that governs it
# is in docs/contributors/cli.md ("Help is the manual").
HELP_MAX_LINES = {(): 30, ("page",): 70, ("crawl",): 80}

# The commands and topics, written out as a source independent of the parser
# and of help_topics.TOPICS.
COMMANDS = ("page", "crawl", "help")
TOPIC_NAMES = ("output", "diagnostics", "text-pages")


def _help(capsys, *command: str) -> str:
    with pytest.raises(SystemExit) as exc:
        cli.main([*command, "--help"])
    assert exc.value.code == 0
    return capsys.readouterr().out


def _topic(capsys, name: str) -> str:
    assert cli.main(["help", name]) == ExitCode.SUCCESS
    return capsys.readouterr().out


class TestHelp:
    @pytest.mark.parametrize("command", list(HELP_MAX_LINES))
    def test_fits_its_line_cap_at_80_columns(self, capsys, monkeypatch, command):
        monkeypatch.setenv("COLUMNS", "80")
        lines = _help(capsys, *command).splitlines()
        assert len(lines) <= HELP_MAX_LINES[command]

    @pytest.mark.parametrize("command", ["page", "crawl"])
    def test_documents_configuration_precedence(self, capsys, command):
        out = _help(capsys, command)
        assert "flag > WEBHARVEST_* environment variable > default" in out
        assert "--log-level LEVEL" in out
        assert "WEBHARVEST_LOG_LEVEL" in out
        assert "default: warning" in out
        assert "--[no-]download-images" in out
        assert "WEBHARVEST_DOWNLOAD_IMAGES" in out
        assert "default: off" in out
        assert "at info show each wait between requests" in " ".join(out.split())
        assert "--render MODE" in out
        assert "WEBHARVEST_RENDER" in out
        assert "default: auto" in out
        assert "WEBHARVEST_CHROME" in out
        assert "--[no-]wayback" in out
        assert "WEBHARVEST_WAYBACK" in out

    @pytest.mark.parametrize("command", list(HELP_MAX_LINES))
    def test_documents_every_exit_code(self, capsys, command):
        exit_codes = _help(capsys, *command).split("exit codes of a harvest:")[1]
        for code in ExitCode:
            assert f"  {code.value}  " in exit_codes, code.name

    def test_root_says_where_a_harvest_commands_options_go(self, capsys):
        out = " ".join(_help(capsys).split())
        assert (
            "The options of a harvest command, --log-level included, go after it."
            in out
        )

    def test_root_documents_the_exit_codes_of_help(self, capsys):
        out = " ".join(_help(capsys).split())
        assert (
            f"help exits {ExitCode.SUCCESS}, or {ExitCode.ANOMALY} for a name that is"
            " neither a command nor a topic."
        ) in out

    def test_diagnostics_documents_every_code_a_harvest_reports(self, capsys):
        diagnostics = _topic(capsys, "diagnostics")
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
            "max_pages_reached",
            "duplicate",
            "image_download_failed",
            "suspected_loss",
            "render_error",
            "render_unavailable",
            "rendered",
            "wayback",
            "wayback_unavailable",
        ):
            assert f"  {code}  " in diagnostics, code

    def test_diagnostics_says_what_a_page_from_the_wayback_machine_keeps(self, capsys):
        diagnostics = " ".join(_topic(capsys, "diagnostics").split())
        assert (
            "With --wayback, a page that fails, or that robots.txt forbids, is"
            " looked up in the Wayback Machine"
        ) in diagnostics
        assert (
            "keeps its own diagnostics, final_url and http_status, which describe"
            " the live site"
        ) in diagnostics
        assert "A capture is never rendered" in diagnostics
        assert (
            "relative and root-relative links and images stay in the Wayback Machine"
        ) in diagnostics

    def test_diagnostics_says_a_render_replaces_the_static_page(self, capsys):
        diagnostics = " ".join(_topic(capsys, "diagnostics").split())
        assert "final_url and http_status are the render's" in diagnostics

    def test_diagnostics_says_auto_keeps_the_static_page_of_a_failed_render(
        self, capsys
    ):
        diagnostics = " ".join(_topic(capsys, "diagnostics").split())
        assert (
            "Under --render auto, a page Chrome cannot render, or whose render has"
            " no text, keeps its static content"
        ) in diagnostics
        assert '("dns_error: …", "no_content: …")' in diagnostics

    def test_diagnostics_says_always_fails_a_page_chrome_cannot_render(self, capsys):
        diagnostics = " ".join(_topic(capsys, "diagnostics").split())
        assert (
            "With --render always, a page Chrome cannot render fails:"
            " render_unavailable if Chrome cannot start"
        ) in diagnostics

    def test_diagnostics_documents_the_checks_of_a_suspected_loss(self, capsys):
        diagnostics = " ".join(_topic(capsys, "diagnostics").split())
        loss = diagnostics.split("suspected_loss ")[1].split("A 429 or 503")[0]
        assert "failed checks" in loss
        for name in ("text coverage", "h1-h6", "li", "img", "tr", "pre", "→"):
            assert name in loss, name

    def test_diagnostics_documents_the_retry_and_robots_txt_failures(self, capsys):
        diagnostics = " ".join(_topic(capsys, "diagnostics").split())
        assert 'the detail ends "; retried once after <N> s"' in diagnostics
        assert 'the detail starting "robots.txt: "' in diagnostics

    def test_diagnostics_documents_a_binary_text_body(self, capsys):
        diagnostics = " ".join(_topic(capsys, "diagnostics").split())
        assert '"<type>, binary body, not processed"' in diagnostics

    def test_crawl_documents_its_scope_and_its_options(self, capsys):
        out = " ".join(_help(capsys, "crawl").split())
        assert (
            "crawl scope: the host of the seed's final URL (after redirects) and its"
            " directory, or the path itself when its last segment has no extension"
        ) in out
        assert "--prefix URL sets another the same way" in out
        assert "fetch at most N pages, the seed included; default: 40" in out
        assert "URLs past --max-pages are skipped with max_pages_reached" in out
        assert "--prefix and --max-pages have no environment variable" in out

    def test_output_documents_the_origins_and_normalised_urls(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        assert "command page or crawl" in out
        assert "requested: given to page, or crawl's seed" in out
        assert "link, iframe, sitemap: discovered by crawl" in out
        assert "in a crawl, normalised: no fragment" in out
        assert "an empty path as /" in out

    def test_diagnostics_documents_what_a_crawl_skips(self, capsys):
        out = " ".join(_topic(capsys, "diagnostics").split())
        assert '"<type> by its extension, not fetched"' in out
        assert "discovered after --max-pages pages were fetched" in out
        assert "a discovered URL that ended at the final URL of a page" in out

    def test_output_documents_the_output_directory(self, capsys):
        out = _topic(capsys, "output")
        for name in ("manifest.json", "<slug>.md", "final_url", "fetched_at"):
            assert name in out, name

    def test_output_documents_the_images_folder(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        images = out.split("output, in --out-dir DIR:")[1].split("<slug>.images/ ")[1]
        for fact in (
            "NN-<basename>",
            "data:",
            "cannot be decoded keeps only its header",
            "--download-images",
            "title",
        ):
            assert fact in images, fact

    def test_output_lists_the_frontmatter_fields_in_order(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        fields = out.split("Frontmatter fields, in order: ")[1]
        names = (
            "url, final_url, http_status, fetched_at",
            "wayback_url and captured_at",
            "title, author, date_published, date_modified",
            "language, extractor",
            "diagnostics",
            "webharvest_version.",
        )
        positions = [fields.find(name) for name in names]
        assert -1 not in positions, dict(zip(names, positions, strict=True))
        assert positions == sorted(positions)

    def test_output_documents_the_slug_of_a_page_from_the_wayback_machine(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        assert "A page from the Wayback Machine takes the slug of its final_url" in out

    def test_output_documents_the_date_format(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        assert (
            "date_published, date_modified (ISO 8601: a date-time with its offset"
            " when the page gives one, else YYYY-MM-DD)"
        ) in out

    def test_output_documents_the_length_of_a_slug(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        assert f"cut to {SLUG_MAX_CHARS} characters" in out

    def test_output_documents_that_dir_must_be_empty(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        assert (
            "DIR must be missing or empty: a harvest refuses a DIR that holds"
            " anything, hidden files included, so that manifest.json describes"
            " every file in it."
        ) in out

    @pytest.mark.parametrize("command", ["page", "crawl"])
    def test_command_help_documents_that_dir_must_be_empty(self, capsys, command):
        out = " ".join(_help(capsys, command).split())
        assert "(created if missing; must be empty)" in out
        assert "the output directory not empty or not writable" in out

    def test_output_documents_the_check_marks(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        assert (
            "an empty table cell or icon whose class reads as a check mark or a"
            f" cross is written as {YES} or {NO}"
        ) in out

    def test_output_points_to_text_pages(self, capsys):
        out = " ".join(_topic(capsys, "output").split())
        assert (
            "A text page is kept as served instead: see `webharvest help text-pages`."
            in out
        )

    def test_text_pages_documents_their_rules(self, capsys):
        out = " ".join(_topic(capsys, "text-pages").split())
        for fact in (
            "text/plain, text/markdown and text/x-markdown",
            "kept as served",
            "relative to final_url",
            "--download-images does not apply to text pages",
            "passthrough(<type>)",
        ):
            assert fact in out, fact

    def test_text_pages_documents_a_heading_title_as_written(self, capsys):
        out = " ".join(_topic(capsys, "text-pages").split())
        assert "its text as written, Markdown included" in out


def _root_topics(capsys) -> list[str]:
    """The topic names ``webharvest --help`` lists, in order."""
    block = _help(capsys).split("\nhelp topics")[1].split("\n\n")[0]
    return [line.split()[0] for line in block.splitlines()[1:]]


class TestHelpCommand:
    def test_help_alone_prints_the_root_help(self, capsys):
        expected = _help(capsys)

        assert cli.main(["help"]) == ExitCode.SUCCESS

        assert capsys.readouterr().out == expected

    @pytest.mark.parametrize("command", COMMANDS)
    def test_help_of_a_command_prints_its_help(self, capsys, command):
        expected = _help(capsys, command)

        assert cli.main(["help", command]) == ExitCode.SUCCESS

        assert capsys.readouterr().out == expected

    def test_an_unknown_name_exits_2_listing_commands_and_topics(self, capsys):
        assert cli.main(["help", "nope"]) == ExitCode.ANOMALY

        out, err = capsys.readouterr()
        assert out == ""
        assert (
            "webharvest: error: unknown help topic 'nope';"
            f" commands: {', '.join(COMMANDS)}; topics: {', '.join(TOPIC_NAMES)}"
        ) in err

    def test_every_topic_the_root_help_names_exists(self, capsys):
        topics = _root_topics(capsys)
        assert topics == list(TOPIC_NAMES)
        for name in topics:
            assert _topic(capsys, name).strip(), name

    @pytest.mark.parametrize("command", ["page", "crawl"])
    def test_a_harvest_command_points_to_every_topic(self, capsys, command):
        out = _help(capsys, command)
        for name in TOPIC_NAMES:
            assert f"webharvest help {name} " in out, name

    def test_no_topic_shares_a_command_name(self, capsys):
        commands = _help(capsys).split("positional arguments:")[1].split("\n\n")[0]
        # argparse lists the commands under the header line and the COMMAND line
        names = {line.split()[0] for line in commands.splitlines()[2:]}
        assert names == set(COMMANDS)
        assert not names & set(_root_topics(capsys))


def _documented_codes(capsys) -> set[Code]:
    """The diagnostic codes ``help diagnostics`` lists in its table."""
    table = _topic(capsys, "diagnostics")
    codes = {code for code in Code if f"  {code}  " in table}
    assert codes, "no diagnostics table in webharvest help diagnostics"
    return codes


class TestSkill:
    """The shipped skill says what to do with each diagnostic ``page`` reports."""

    def test_points_to_the_diagnostics_topic(self):
        skill = SKILL.read_text(encoding="utf-8")
        assert "`webharvest help diagnostics`" in skill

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
