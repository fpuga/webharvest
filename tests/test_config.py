import pytest

from webharvest.config import ConfigError, Settings, resolve_settings


pytestmark = pytest.mark.unit


def test_log_level_defaults_to_warning():
    assert resolve_settings(
        log_level=None, download_images=None, environ={}
    ) == Settings(log_level="warning", download_images=False)


def test_env_var_beats_default():
    settings = resolve_settings(
        log_level=None, download_images=None, environ={"WEBHARVEST_LOG_LEVEL": "info"}
    )
    assert settings.log_level == "info"


def test_flag_beats_env_var():
    settings = resolve_settings(
        log_level="debug",
        download_images=None,
        environ={"WEBHARVEST_LOG_LEVEL": "error"},
    )
    assert settings.log_level == "debug"


def test_invalid_env_var_names_the_variable_and_the_choices():
    with pytest.raises(ConfigError) as raised:
        resolve_settings(
            log_level=None,
            download_images=None,
            environ={"WEBHARVEST_LOG_LEVEL": "loud"},
        )
    assert str(raised.value) == (
        "invalid WEBHARVEST_LOG_LEVEL 'loud': expected one of debug, info, warning, error"
    )


class TestDownloadImages:
    def test_is_off_by_default(self):
        settings = resolve_settings(log_level=None, download_images=None, environ={})

        assert settings.download_images is False

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("1", True),
            ("true", True),
            ("YES", True),
            ("On", True),
            ("0", False),
            ("false", False),
            ("no", False),
            ("OFF", False),
            ("", False),
        ],
    )
    def test_the_env_var_beats_the_default(self, value, expected):
        settings = resolve_settings(
            log_level=None,
            download_images=None,
            environ={"WEBHARVEST_DOWNLOAD_IMAGES": value},
        )

        assert settings.download_images is expected

    @pytest.mark.parametrize(("flag", "env"), [(True, "0"), (False, "1")])
    def test_the_flag_beats_the_env_var(self, flag, env):
        settings = resolve_settings(
            log_level=None,
            download_images=flag,
            environ={"WEBHARVEST_DOWNLOAD_IMAGES": env},
        )

        assert settings.download_images is flag

    def test_an_invalid_env_var_names_the_variable_and_the_values(self):
        with pytest.raises(ConfigError) as raised:
            resolve_settings(
                log_level=None,
                download_images=None,
                environ={"WEBHARVEST_DOWNLOAD_IMAGES": "maybe"},
            )

        assert str(raised.value) == (
            "invalid WEBHARVEST_DOWNLOAD_IMAGES 'maybe':"
            " expected 1, true, yes, on, 0, false, no or off"
        )
