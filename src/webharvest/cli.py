"""The composition root: arguments, ``--help``, adapters, printing and exit codes."""

import argparse
import logging
import os
import signal
import sys
import traceback
from collections.abc import Generator, Mapping
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, sleep

from webharvest import __version__
from webharvest.chrome import (
    ChromeRenderer,  # noqa: TID251 - the composition root
    find_chrome,
)
from webharvest.config import (
    CHROME_ENV,
    DEFAULT_DOWNLOAD_IMAGES,
    DEFAULT_LOG_LEVEL,
    DEFAULT_RENDER,
    DEFAULT_WAYBACK,
    DOWNLOAD_IMAGES_ENV,
    FALSE_VALUES,
    LOG_LEVEL_ENV,
    LOG_LEVELS,
    RENDER_ENV,
    RENDER_MODES,
    TRUE_VALUES,
    WAYBACK_ENV,
    ConfigError,
    Flags,
    Settings,
    resolve_settings,
)
from webharvest.crawl import DEFAULT_MAX_PAGES, Crawl
from webharvest.exit_code import ExitCode, exit_code_for
from webharvest.fetch import HttpxFetcher  # noqa: TID251 - the composition root
from webharvest.harvest import HarvestRequest, InvalidRequestError, harvest
from webharvest.help_topics import TOPICS, find_topic
from webharvest.output import OutputDirError, manifest_path
from webharvest.polite import Clock
from webharvest.summary import summary


logger = logging.getLogger("webharvest")


def main(argv: list[str] | None = None) -> int:
    parsers = build_parsers()
    args = parsers.root.parse_args(argv)
    if args.command == "help":
        return _print_help(parsers, args.name)
    try:
        settings = resolve_settings(
            Flags(
                log_level=args.log_level,
                download_images=args.download_images,
                render=args.render,
                wayback=args.wayback,
            ),
            os.environ,
        )
        chrome = _chrome(settings) if settings.render.uses_browser else None
        request = HarvestRequest(
            urls=tuple(args.urls),
            out_dir=args.out_dir,
            download_images=settings.download_images,
            render=settings.render,
            wayback=settings.wayback,
            crawl=_crawl(args),
        )
    except (ConfigError, InvalidRequestError) as e:
        return _fail(str(e), ExitCode.ANOMALY)
    if settings.render.required and chrome is None:
        return _fail(
            "--render always needs Chrome or Chromium, and none was found;"
            f" set {CHROME_ENV} to its path",
            ExitCode.ANOMALY,
        )
    _configure_logging(settings.log_level)
    logger.debug("settings: %s; Chrome: %s", settings, chrome)
    return _run(request, chrome)


def _crawl(args: argparse.Namespace) -> Crawl | None:
    """The crawl ``crawl``'s options ask for; ``None`` for ``page``."""
    if args.command != "crawl":
        return None
    return Crawl(prefix=args.prefix, max_pages=args.max_pages)


def _chrome(settings: Settings) -> str | None:
    """The browser's path: the configured one, which must be a file, else one found.

    Called only when the harvest may render: with ``--render never`` the
    configured path is not checked.
    """
    if settings.chrome is None:
        return find_chrome()
    if not Path(settings.chrome).is_file():
        raise ConfigError(f"invalid {CHROME_ENV} {settings.chrome!r}: not a file")
    return settings.chrome


def _print_help(parsers: Parsers, name: str | None) -> int:
    """Print what ``webharvest help [NAME]`` asks for: a command's help or a topic."""
    if name is None:
        parsers.root.print_help()
    elif name in parsers.commands:
        parsers.commands[name].print_help()
    elif topic := find_topic(name):
        print(topic.text)
    else:
        return _fail(
            f"unknown help topic {name!r}; commands: {', '.join(parsers.commands)};"
            f" topics: {', '.join(each.name for each in TOPICS)}",
            ExitCode.ANOMALY,
        )
    return ExitCode.SUCCESS


def _run(request: HarvestRequest, chrome: str | None) -> int:
    """Harvest ``request``, print the summary and return the exit code.

    Anything but a known error is a bug: its traceback goes to stderr and the
    exit code is ``ANOMALY``, as the output contract wants for internal errors.
    """
    try:
        with (
            _terminate_interrupts(),
            HttpxFetcher() as fetcher,
            _renderer(chrome) as renderer,
        ):
            manifest = harvest(
                request,
                fetcher=fetcher,
                renderer=renderer,
                clock=Clock(sleep=sleep, monotonic=monotonic),
            )
    except OutputDirError as e:
        return _fail(str(e), ExitCode.ANOMALY)
    except KeyboardInterrupt:
        return _fail(_interrupted(manifest_path(request.out_dir)), ExitCode.ANOMALY)
    except Exception as e:  # noqa: BLE001 - reported with its traceback
        traceback.print_exc()
        return _fail(f"internal error, a bug in webharvest: {e}", ExitCode.ANOMALY)
    print(summary(manifest, manifest_path(request.out_dir)))
    return exit_code_for(manifest.records)


def _renderer(chrome: str | None) -> AbstractContextManager[ChromeRenderer | None]:
    """The harvest's renderer over the Chrome at ``chrome``, ``None`` without one.

    Chrome itself starts only if a page is rendered.
    """
    if chrome is None:
        return nullcontext()
    return ChromeRenderer(chrome, monotonic=monotonic)


@contextmanager
def _terminate_interrupts() -> Generator[None]:
    """Make SIGTERM interrupt as Ctrl+C does, so that it exits 2 with the manifest.

    SIGTERM is what a harness sends when an agent's command times out; Python
    would otherwise die at once, with no message and exit code 143.
    """
    previous = signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def _interrupted(manifest: Path) -> str:
    if not manifest.exists():
        return "interrupted before any page was harvested"
    return f"interrupted; {manifest} holds the pages done"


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


@dataclass(frozen=True)
class Parsers:
    """The root parser, and each command's parser by its name."""

    root: argparse.ArgumentParser
    commands: Mapping[str, argparse.ArgumentParser]


def build_parsers() -> Parsers:
    parser = argparse.ArgumentParser(
        prog="webharvest",
        description="Harvest web pages as faithful Markdown, with explicit diagnostics.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    # Options shared by the harvest commands go after the command
    # (`webharvest page --log-level …`); `help` takes none of them.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--log-level",
        choices=LOG_LEVELS,
        metavar="LEVEL",
        help=f"verbosity of webharvest's own logs on stderr: {', '.join(LOG_LEVELS)}",
    )
    # Options of every harvest command, after its own description and arguments.
    harvesting = argparse.ArgumentParser(add_help=False)
    harvesting.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        metavar="DIR",
        help="where to write the Markdown files and manifest.json"
        " (created if missing; must be empty)",
    )
    harvesting.add_argument(
        "--download-images",
        action=argparse.BooleanOptionalAction,
        help="download each page's web images into <slug>.images/"
        f" (data: images are always saved there); default: {_on_off(DEFAULT_DOWNLOAD_IMAGES)}",
    )
    harvesting.add_argument(
        "--render",
        choices=RENDER_MODES,
        metavar="MODE",
        help="load HTML pages in Chrome and take their DOM after their JavaScript"
        f" ran: auto (when it looks needed), always or never; default: {DEFAULT_RENDER}",
    )
    harvesting.add_argument(
        "--wayback",
        action=argparse.BooleanOptionalAction,
        help="harvest the latest Wayback Machine capture of a page that fails or"
        f" that robots.txt forbids; default: {_on_off(DEFAULT_WAYBACK)}",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    page = commands.add_parser(
        "page",
        parents=[common, harvesting],
        help="harvest the given URLs, without following links",
        description="Harvest each URL given, without following its links.",
        epilog=_PAGE_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    page.add_argument(
        "urls", nargs="+", metavar="URL", help="an http or https URL to harvest"
    )
    crawl = commands.add_parser(
        "crawl",
        parents=[common, harvesting],
        help="harvest a URL and the pages it leads to, inside its directory",
        description="Harvest the seed URL and the pages it leads to in its crawl"
        " scope, breadth\nfirst: its links, frames and iframes, and its host's sitemaps.",
        epilog=_CRAWL_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    crawl.add_argument(
        "urls", nargs=1, metavar="URL", help="the seed: an http or https URL"
    )
    crawl.add_argument(
        "--prefix",
        metavar="URL",
        help="crawl inside this URL's directory instead of the seed's",
    )
    crawl.add_argument(
        "--max-pages",
        type=int,
        default=DEFAULT_MAX_PAGES,
        metavar="N",
        help=f"fetch at most N pages, the seed included; default: {DEFAULT_MAX_PAGES}",
    )
    help_ = commands.add_parser(
        "help",
        help="show the help of a command or a topic",
        description="Show the help of a command, or a topic of webharvest's manual.",
    )
    help_.add_argument(
        "name",
        nargs="?",
        metavar="COMMAND|TOPIC",
        help="a command, or a help topic webharvest --help lists",
    )
    return Parsers(root=parser, commands=commands.choices)


def _on_off(value: bool) -> str:  # noqa: FBT001 - a value to show, not an option
    """A yes/no setting's value as ``--help`` shows it."""
    return "on" if value else "off"


_EXIT_CODES = f"""\
exit codes of a harvest:
  {ExitCode.SUCCESS}  every requested URL harvested, and no discovered URL failed
  {ExitCode.BUSINESS_ERROR}  no page harvested
  {ExitCode.ANOMALY}  invalid usage or configuration, an internal error, the output directory
     not empty or not writable, or an interruption by Ctrl+C (SIGINT) or SIGTERM
     (manifest.json keeps the pages done)
  {ExitCode.PARTIAL}  some page harvested, but a requested URL was not, or a discovered URL
     failed"""


def _topic_list(heading: str, prefix: str) -> str:
    """The help topics as a layer-1 help lists them: each with when to read it."""
    width = max(len(topic.name) for topic in TOPICS)
    lines = (
        f"  {prefix}{topic.name:<{width}}  {topic.when_to_read}" for topic in TOPICS
    )
    return "\n".join((heading, *lines))


_ROOT_TOPICS = _topic_list("help topics, read with `webharvest help <topic>`:", "")

_HARVEST_TOPICS = _topic_list("help topics, to interpret a result:", "webharvest help ")

_CONFIGURATION = f"""\
configuration (flag > WEBHARVEST_* environment variable > default):
  --log-level LEVEL        {LOG_LEVEL_ENV}         default: {DEFAULT_LOG_LEVEL}
  --[no-]download-images   {DOWNLOAD_IMAGES_ENV}   default: {_on_off(DEFAULT_DOWNLOAD_IMAGES)}
  --render MODE            {RENDER_ENV}            default: {DEFAULT_RENDER}
  --[no-]wayback           {WAYBACK_ENV}           default: {_on_off(DEFAULT_WAYBACK)}
  (no flag)                {CHROME_ENV}            default: found on PATH
A yes/no variable takes {", ".join(TRUE_VALUES)} or {", ".join(FALSE_VALUES)}, in any case;
an empty variable is unset.
Logs debug webharvest itself, and at info show each wait between requests
to one host; they go to stderr as `webharvest: <level>: <message>`."""

_HARVEST_OUTPUT = """\
output, in --out-dir DIR:
  manifest.json   the record of the harvest: each URL's outcome and diagnostics
  <slug>.md       one per harvested page: a YAML frontmatter, then Markdown
  <slug>.images/  the images saved from the page, if any
Look at the exit code first, then the summary on stdout, then manifest.json.
stderr carries webharvest's errors and logs only."""

_PAGE_EXAMPLES = """\
examples:
  webharvest page https://example.com/docs/intro --out-dir harvest
  webharvest page https://example.com/a https://example.com/b \\
    --download-images --out-dir harvest"""

_CRAWL_SCOPE = """\
crawl scope: the host of the seed's final URL (after redirects) and its
directory, or the path itself when its last segment has no extension (/sdc
covers /sdc/…, not /sdc16); --prefix URL sets another the same way.
URLs past --max-pages are skipped with max_pages_reached; read them in
manifest.json. --prefix and --max-pages have no environment variable."""

_CRAWL_EXAMPLES = """\
examples:
  webharvest crawl https://example.com/docs/ --out-dir harvest
  webharvest crawl https://example.com/docs/intro.html --max-pages 100 \\
    --prefix https://example.com/docs/guide/ --out-dir harvest"""

_PAGE_EPILOG = f"""\
{_CONFIGURATION}

{_HARVEST_OUTPUT}

{_EXIT_CODES}

{_HARVEST_TOPICS}

{_PAGE_EXAMPLES}"""

_CRAWL_EPILOG = f"""\
{_CRAWL_SCOPE}

{_CONFIGURATION}

{_HARVEST_OUTPUT}

{_EXIT_CODES}

{_HARVEST_TOPICS}

{_CRAWL_EXAMPLES}"""

_EPILOG = f"""\
The options of a harvest command, --log-level included, go after it.

{_ROOT_TOPICS}

{_EXIT_CODES}
help exits {ExitCode.SUCCESS}, or {ExitCode.ANOMALY} for a name that is neither a command nor a topic."""
