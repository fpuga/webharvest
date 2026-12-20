"""Settings and their precedence: flag > ``WEBHARVEST_*`` env var > default.

Only ``cli.py`` reads the environment; it passes it in here.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from webharvest.render import RenderMode


LOG_LEVELS = ("debug", "info", "warning", "error")
DEFAULT_LOG_LEVEL = "warning"
LOG_LEVEL_ENV = "WEBHARVEST_LOG_LEVEL"
DEFAULT_DOWNLOAD_IMAGES = False
DOWNLOAD_IMAGES_ENV = "WEBHARVEST_DOWNLOAD_IMAGES"
DEFAULT_RENDER = RenderMode.AUTO
RENDER_ENV = "WEBHARVEST_RENDER"
RENDER_MODES = tuple(mode.value for mode in RenderMode)
DEFAULT_WAYBACK = False
WAYBACK_ENV = "WEBHARVEST_WAYBACK"
CHROME_ENV = "WEBHARVEST_CHROME"
"""The browser's path; it has no flag (ticket 04)."""
TRUE_VALUES = ("1", "true", "yes", "on")
FALSE_VALUES = ("0", "false", "no", "off")
"""What a yes/no environment variable accepts, in any case."""


class ConfigError(Exception):
    """Unusable configuration. The message says which setting and how to fix it."""


@dataclass(frozen=True)
class Settings:
    log_level: str
    download_images: bool
    render: RenderMode
    chrome: str | None
    """The browser's path as configured; ``None`` to look in the usual places."""
    wayback: bool


@dataclass(frozen=True)
class Flags:
    """The settings given as flags; ``None`` is a flag not given."""

    log_level: str | None = None
    download_images: bool | None = None
    render: str | None = None
    wayback: bool | None = None


def resolve_settings(flags: Flags, environ: Mapping[str, str]) -> Settings:
    """Resolve each setting from its flag, then its env var, then its default.

    An empty env var counts as unset. Flags are validated by the parser.
    Whether the browser's path exists is the CLI's to check: this module
    does no I/O.
    """
    return Settings(
        log_level=(
            flags.log_level
            or _env_choice(environ, LOG_LEVEL_ENV, LOG_LEVELS)
            or DEFAULT_LOG_LEVEL
        ),
        download_images=_yes_no(
            flags.download_images, environ, DOWNLOAD_IMAGES_ENV, DEFAULT_DOWNLOAD_IMAGES
        ),
        render=RenderMode(
            flags.render
            or _env_choice(environ, RENDER_ENV, RENDER_MODES)
            or DEFAULT_RENDER
        ),
        chrome=environ.get(CHROME_ENV) or None,
        wayback=_yes_no(flags.wayback, environ, WAYBACK_ENV, DEFAULT_WAYBACK),
    )


def _yes_no(
    flag: bool | None,  # noqa: FBT001 - a flag's value, not an option
    environ: Mapping[str, str],
    name: str,
    default: bool,  # noqa: FBT001
) -> bool:
    """A yes/no setting: its flag, else its env var ``name``, else ``default``."""
    if flag is not None:
        return flag
    value = _env_bool(environ, name)
    return default if value is None else value


def _env_choice(
    environ: Mapping[str, str], name: str, choices: tuple[str, ...]
) -> str | None:
    value = environ.get(name)
    if value and value not in choices:
        raise ConfigError(
            f"invalid {name} {value!r}: expected one of {', '.join(choices)}"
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
