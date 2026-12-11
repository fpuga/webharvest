import tomllib
from pathlib import Path

import pytest

from webharvest import cli
from webharvest.exit_code import ExitCode


pytestmark = pytest.mark.cli

PYPROJECT = Path(__file__).parents[1] / "pyproject.toml"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.delenv("WEBHARVEST_LOG_LEVEL", raising=False)


def test_version_prints_the_pyproject_version(capsys):
    expected = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"][
        "version"
    ]
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == f"webharvest {expected}\n"


def test_log_level_flag_shows_debug_logs_on_stderr(capsys):
    assert cli.main(["--log-level", "debug"]) == 0
    err = capsys.readouterr().err
    assert err.startswith("webharvest: debug: ")


def test_log_level_env_var_shows_debug_logs_on_stderr(monkeypatch, capsys):
    monkeypatch.setenv("WEBHARVEST_LOG_LEVEL", "debug")
    assert cli.main([]) == 0
    assert capsys.readouterr().err.startswith("webharvest: debug: ")


def test_default_log_level_keeps_stderr_quiet(capsys):
    assert cli.main([]) == 0
    assert capsys.readouterr().err == ""


def test_invalid_log_level_env_var_is_a_configuration_error(monkeypatch, capsys):
    monkeypatch.setenv("WEBHARVEST_LOG_LEVEL", "loud")
    assert cli.main([]) == 2
    assert capsys.readouterr().err == (
        "webharvest: error: invalid WEBHARVEST_LOG_LEVEL 'loud':"
        " expected one of debug, info, warning, error\n"
    )


def _help(capsys) -> str:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    return capsys.readouterr().out


def test_help_documents_configuration_precedence(capsys):
    out = _help(capsys)
    assert "flag > WEBHARVEST_* environment variable > default" in out
    assert "--log-level LEVEL" in out
    assert "WEBHARVEST_LOG_LEVEL" in out
    assert "default: warning" in out


def test_help_documents_every_exit_code(capsys):
    exit_codes = _help(capsys).split("exit codes:")[1]
    for code in ExitCode:
        assert f"{code.value} " in exit_codes, code.name
