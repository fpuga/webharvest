import pytest

from webharvest.config import ConfigError, Settings, resolve_settings


pytestmark = pytest.mark.unit


def test_log_level_defaults_to_warning():
    assert resolve_settings(log_level=None, environ={}) == Settings(log_level="warning")


def test_env_var_beats_default():
    settings = resolve_settings(
        log_level=None, environ={"WEBHARVEST_LOG_LEVEL": "info"}
    )
    assert settings.log_level == "info"


def test_flag_beats_env_var():
    settings = resolve_settings(
        log_level="debug", environ={"WEBHARVEST_LOG_LEVEL": "error"}
    )
    assert settings.log_level == "debug"


def test_invalid_env_var_names_the_variable_and_the_choices():
    with pytest.raises(ConfigError) as raised:
        resolve_settings(log_level=None, environ={"WEBHARVEST_LOG_LEVEL": "loud"})
    assert str(raised.value) == (
        "invalid WEBHARVEST_LOG_LEVEL 'loud': expected one of debug, info, warning, error"
    )
