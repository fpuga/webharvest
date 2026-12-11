"""Settings and their precedence: flag > ``WEBHARVEST_*`` env var > default.

Only ``cli.py`` reads the environment; it passes it in here.
"""

from collections.abc import Mapping
from dataclasses import dataclass


LOG_LEVELS = ("debug", "info", "warning", "error")
DEFAULT_LOG_LEVEL = "warning"
LOG_LEVEL_ENV = "WEBHARVEST_LOG_LEVEL"


class ConfigError(Exception):
    """Unusable configuration. The message says which setting and how to fix it."""


@dataclass(frozen=True)
class Settings:
    log_level: str


def resolve_settings(*, log_level: str | None, environ: Mapping[str, str]) -> Settings:
    """Resolve each setting from its flag, then its env var, then its default.

    An empty env var counts as unset. Flags are validated by the parser.
    """
    return Settings(log_level=log_level or _env_log_level(environ) or DEFAULT_LOG_LEVEL)


def _env_log_level(environ: Mapping[str, str]) -> str | None:
    value = environ.get(LOG_LEVEL_ENV)
    if value and value not in LOG_LEVELS:
        raise ConfigError(
            f"invalid {LOG_LEVEL_ENV} {value!r}: expected one of {', '.join(LOG_LEVELS)}"
        )
    return value
