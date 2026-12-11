"""Command line entry point of ``webharvest``."""

import argparse
import logging
import os
import sys

from webharvest import __version__
from webharvest.config import (
    DEFAULT_LOG_LEVEL,
    LOG_LEVEL_ENV,
    LOG_LEVELS,
    ConfigError,
    resolve_settings,
)
from webharvest.exit_code import ExitCode


logger = logging.getLogger("webharvest")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = resolve_settings(log_level=args.log_level, environ=os.environ)
    except ConfigError as e:
        return _fail(str(e), ExitCode.ANOMALY)
    _configure_logging(settings.log_level)
    logger.debug("settings: %s", settings)
    return ExitCode.SUCCESS


def _fail(message: str, code: ExitCode) -> int:
    print(f"webharvest: error: {message}", file=sys.stderr)
    return code


def _configure_logging(level: str) -> None:
    """Send the package's logs to stderr as ``webharvest: <level>: <message>``."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_Formatter())
    logger.handlers = [handler]
    logger.setLevel(level.upper())
    logger.propagate = False


class _Formatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return f"webharvest: {record.levelname.lower()}: {record.getMessage()}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="webharvest",
        description="Harvest web pages as faithful Markdown, with explicit diagnostics.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--log-level",
        choices=LOG_LEVELS,
        metavar="LEVEL",
        help=f"verbosity of webharvest's own logs on stderr: {', '.join(LOG_LEVELS)}",
    )
    return parser


_EPILOG = f"""\
Logs only debug webharvest itself; they go to stderr as
`webharvest: <level>: <message>`.

configuration (flag > WEBHARVEST_* environment variable > default):
  --log-level LEVEL   {LOG_LEVEL_ENV}   default: {DEFAULT_LOG_LEVEL}

exit codes: {ExitCode.SUCCESS} success, {ExitCode.BUSINESS_ERROR} harvest failed, \
{ExitCode.ANOMALY} usage or configuration error."""
