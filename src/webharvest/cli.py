"""Command line entry point of ``webharvest``."""

import argparse
import logging
import os
import signal
import sys
import traceback
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

from webharvest import __version__
from webharvest.config import (
    DEFAULT_DOWNLOAD_IMAGES,
    DEFAULT_LOG_LEVEL,
    DOWNLOAD_IMAGES_ENV,
    FALSE_VALUES,
    LOG_LEVEL_ENV,
    LOG_LEVELS,
    TRUE_VALUES,
    ConfigError,
    resolve_settings,
)
from webharvest.exit_code import ExitCode, exit_code_for
from webharvest.fetch import HttpxFetcher  # noqa: TID251 - the composition root
from webharvest.harvest import HarvestRequest, InvalidRequestError, harvest
from webharvest.output import SLUG_MAX_CHARS, OutputDirError, manifest_path
from webharvest.polite import Clock
from webharvest.prepass import NO, YES
from webharvest.summary import MAX_PAGE_LINES, summary


logger = logging.getLogger("webharvest")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = resolve_settings(
            log_level=args.log_level,
            download_images=args.download_images,
            environ=os.environ,
        )
        request = HarvestRequest(
            urls=tuple(args.urls),
            out_dir=args.out_dir,
            download_images=settings.download_images,
        )
    except (ConfigError, InvalidRequestError) as e:
        return _fail(str(e), ExitCode.ANOMALY)
    _configure_logging(settings.log_level)
    logger.debug("settings: %s", settings)
    return _run(request)


def _run(request: HarvestRequest) -> int:
    """Harvest ``request``, print the summary and return the exit code.

    Anything but a known error is a bug: its traceback goes to stderr and the
    exit code is ``ANOMALY``, as the output contract wants for internal errors.
    """
    try:
        with _terminate_interrupts(), HttpxFetcher() as fetcher:
            manifest = harvest(
                request,
                fetcher=fetcher,
                renderer=None,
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
    # Options shared by every subcommand go after it: `webharvest page --log-level …`.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--log-level",
        choices=LOG_LEVELS,
        metavar="LEVEL",
        help=f"verbosity of webharvest's own logs on stderr: {', '.join(LOG_LEVELS)}",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    page = commands.add_parser(
        "page",
        parents=[common],
        help="harvest the given URLs, without following links",
        description="Harvest each URL given, without following its links.",
        epilog=_PAGE_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    page.add_argument(
        "urls", nargs="+", metavar="URL", help="an http or https URL to harvest"
    )
    page.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        metavar="DIR",
        help="where to write the Markdown files and manifest.json (created if missing)",
    )
    page.add_argument(
        "--download-images",
        action=argparse.BooleanOptionalAction,
        help="download each page's web images into <slug>.images/"
        f" (data: images are always saved there); default: {_on_off(DEFAULT_DOWNLOAD_IMAGES)}",
    )
    return parser


def _on_off(value: bool) -> str:  # noqa: FBT001 - a value to show, not an option
    """A yes/no setting's value as ``--help`` shows it."""
    return "on" if value else "off"


_OUTPUT = f"""\
output, in --out-dir DIR:
  manifest.json  the record of the harvest, rewritten after each page:
      {{"run": {{"webharvest_version", "command", "started_at"}},
       "pages": [{{"url", "final_url", "origin", "outcome", "http_status",
                  "file", "diagnostics": [{{"code", "detail"}}]}}]}}
    url          as requested, before redirects
    final_url    the URL that answered, after redirects; null without a response
    origin       requested
    outcome      harvested: content saved in "file"
                 failed: the site or the network prevented getting content
                 skipped: webharvest chose not to process the page
    http_status  null without an HTTP response
    file         the page's Markdown file in DIR; null unless harvested
    diagnostics  coded facts about the page; "detail" is free text
  <slug>.md      one per harvested page: a YAML frontmatter, then the Markdown of
                 the page's main content. <slug> is final_url's host, path and
                 query in lower case, other characters as "-", cut to
                 {SLUG_MAX_CHARS} characters, with "-2", "-3"… when taken.
                 Frontmatter fields, in order: url, final_url, http_status,
                 fetched_at (UTC, ISO 8601), title, author, date_published,
                 date_modified (ISO 8601: a date-time with its offset when the
                 page gives one, else YYYY-MM-DD), language, extractor (the
                 stages used; informative, not stable), diagnostics (the
                 codes), webharvest_version. A field that was not found is
                 omitted. In the Markdown, an empty table cell or icon whose
                 class reads as a check mark or a cross is written as {YES} or {NO}.
                 A text page (text/plain, text/markdown and text/x-markdown)
                 is kept as served, not extracted: only its line endings
                 become LF and it ends with one newline; its own leading YAML
                 frontmatter is kept in a ```yaml code block, and gives the
                 title, else its first "# " heading does, its text as written,
                 Markdown included, when only blank and quoted (">") lines
                 come before it; its extractor is passthrough(<type>). Its
                 relative links stay relative to final_url, and its images
                 stay as written: --download-images does not apply to text
                 pages.
  <slug>.images/ the images of <slug>.md, named NN-<basename>, NN being the
                 image's position in the page; links to them are relative to
                 <slug>.md. Inline data: images are always decoded here, with
                 their media type's extension; one that cannot be decoded
                 keeps only its header (data:image/png;base64,) and the page
                 gets image_download_failed. With --download-images, web
                 images are downloaded here too and written as
                 ![alt](<slug>.images/NN-<basename> "<original URL>"), the
                 original URL as title; an image that cannot be saved keeps
                 its URL and the page gets image_download_failed. Without it,
                 web images stay as ![alt](<absolute URL>).
  The body of an error status or a challenge is never saved as content.
  DIR may already hold files: manifest.json lists only this run's pages, a
  page's files replace those of the same name, and other files are kept.

stdout: a summary, one line per page: failed, then harvested with diagnostics,
then harvested, then skipped. At most {MAX_PAGE_LINES} page lines, failed and requested
pages first; discovered URLs skipped for the same reason share a line. The
last line gives the totals and the manifest's path.
stderr: webharvest's errors and logs only.

diagnostics (code, outcome, meaning):
  dns_error                 failed     the host name does not resolve
  connect_timeout           failed     no connection within the time limit
  read_timeout              failed     the server stopped sending data, or the
                                       whole response took too long
  connection_error          failed     refused, reset, closed, a redirect loop…
  tls_error                 failed     the TLS handshake or certificate failed
  http_error                failed     a 4xx/5xx status, in http_status; detail has
                                       the reason and Retry-After when sent
  challenge                 failed     a WAF or anti-bot block, whatever the status;
                                       detail names the vendor
  no_content                failed     no text could be extracted from the page
  robots_disallowed         skipped    the site's robots.txt forbids the page, or
                                       answered a 5xx status, which forbids the
                                       whole site; the page is not fetched
  unsupported_content_type  skipped    neither HTML nor text (a PDF says "PDF, not
                                       processed"); a text type with a binary body
                                       says "<type>, binary body, not processed"
  image_download_failed     harvested  an image could not be saved and keeps its
                                       URL; detail says how many and why
  suspected_loss            harvested  the Markdown may miss part of the page's
                                       main content; detail lists the failed
                                       checks: "text coverage 0.64" (the
                                       share of its words in the Markdown),
                                       and counts of h1-h6, li, img, tr and
                                       pre, page→Markdown ("li 123→22")
  A 429 or 503 whose Retry-After asks for a short wait is tried once more after
  it; if that fails too, the detail ends "; retried once after <N> s". A site
  whose robots.txt cannot be fetched, or answers with a challenge, fails each
  of its pages with that code, the detail starting "robots.txt: ", without
  fetching them.

exit codes:
  {ExitCode.SUCCESS}  every requested URL harvested, and no discovered URL failed
  {ExitCode.BUSINESS_ERROR}  no page harvested
  {ExitCode.ANOMALY}  invalid usage or configuration, an internal error, DIR not
     writable, or an interruption by Ctrl+C (SIGINT) or SIGTERM
     (manifest.json keeps the pages done)
  {ExitCode.PARTIAL}  some page harvested, but a requested URL was not, or a
     discovered URL failed"""

_CONFIGURATION = f"""\
configuration (flag > WEBHARVEST_* environment variable > default):
  --log-level LEVEL        {LOG_LEVEL_ENV}         default: {DEFAULT_LOG_LEVEL}
  --[no-]download-images   {DOWNLOAD_IMAGES_ENV}   default: {_on_off(DEFAULT_DOWNLOAD_IMAGES)}
A yes/no variable takes {", ".join(TRUE_VALUES)} or {", ".join(FALSE_VALUES)}, in any case;
an empty variable is unset.
Logs debug webharvest itself, and at info show each wait between requests
to one host; they go to stderr as `webharvest: <level>: <message>`."""

_PAGE_EPILOG = f"""\
{_CONFIGURATION}

{_OUTPUT}"""

_EPILOG = f"""\
Options shared by the commands go after the command:
  webharvest page --log-level debug URL --out-dir DIR

{_PAGE_EPILOG}"""
