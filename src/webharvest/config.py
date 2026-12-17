"""Settings and their precedence: flag > ``WEBHARVEST_*`` env var > default.

Only ``cli.py`` reads the environment; it passes it in here.
"""

from collections.abc import Mapping
from dataclasses import dataclass


LOG_LEVELS = ("debug", "info", "warning", "error")
DEFAULT_LOG_LEVEL = "warning"
LOG_LEVEL_ENV = "WEBHARVEST_LOG_LEVEL"
DEFAULT_DOWNLOAD_IMAGES = False
DOWNLOAD_IMAGES_ENV = "WEBHARVEST_DOWNLOAD_IMAGES"
TRUE_VALUES = ("1", "true", "yes", "on")
FALSE_VALUES = ("0", "false", "no", "off")
"""What a yes/no environment variable accepts, in any case."""


class ConfigError(Exception):
    """Unusable configuration. The message says which setting and how to fix it."""


@dataclass(frozen=True)
class Settings:
    log_level: str
    download_images: bool


def resolve_settings(
    *, log_level: str | None, download_images: bool | None, environ: Mapping[str, str]
) -> Settings:
    """Resolve each setting from its flag, then its env var, then its default.

    ``None`` is a flag not given. An empty env var counts as unset. Flags are
    validated by the parser.
    """
    if download_images is None:
        download_images = _env_bool(environ, DOWNLOAD_IMAGES_ENV)
    return Settings(
        log_level=log_level or _env_log_level(environ) or DEFAULT_LOG_LEVEL,
        download_images=(
            DEFAULT_DOWNLOAD_IMAGES if download_images is None else download_images
        ),
    )


def _env_log_level(environ: Mapping[str, str]) -> str | None:
    value = environ.get(LOG_LEVEL_ENV)
    if value and value not in LOG_LEVELS:
        raise ConfigError(
            f"invalid {LOG_LEVEL_ENV} {value!r}: expected one of {', '.join(LOG_LEVELS)}"
        )
    return value


def _env_bool(environ: Mapping[str, str], name: str) -> bool | None:
    value = environ.get(name, "")
    if not value:
        return None
    if value.lower() in TRUE_VALUES:
        return True
    if value.lower() in FALSE_VALUES:
        return False
    values = (*TRUE_VALUES, *FALSE_VALUES)
    raise ConfigError(
        f"invalid {name} {value!r}: expected {', '.join(values[:-1])} or {values[-1]}"
    )
