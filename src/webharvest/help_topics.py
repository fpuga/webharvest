"""The topics of ``webharvest help <topic>``: what is needed to interpret a result.

Each command's ``--help`` says how to call it and what to look at first; a
topic holds what an agent reads only to interpret one result. Both are the
output contract, owned as ``AGENTS.md`` says.
"""

from dataclasses import dataclass

from webharvest.output import SLUG_MAX_CHARS
from webharvest.prepass import NO, YES
from webharvest.summary import MAX_PAGE_LINES


@dataclass(frozen=True)
class Topic:
    """One topic: its name, when to read it, and its text."""

    name: str
    when_to_read: str
    text: str


_OUTPUT = f"""\
output, in --out-dir DIR:
  manifest.json  the record of the harvest, rewritten after each page:
      {{"run": {{"webharvest_version", "command", "started_at"}},
       "pages": [{{"url", "final_url", "origin", "outcome", "http_status",
                  "file", "diagnostics": [{{"code", "detail"}}]}}]}}
    command      page or crawl
    url          as requested or discovered, before redirects; in a crawl,
                 normalised: no fragment, scheme and host in lower case, no
                 default port, an empty path as /, %xx escapes in upper case,
                 and https on the host of an https seed
    final_url    the URL that answered, after redirects; null without a response
    origin       requested: given to page, or crawl's seed
                 link, iframe, sitemap: discovered by crawl in an <a href>,
                 an <iframe> or <frame src>, or a sitemap of the host
    outcome      harvested: content saved in "file"
                 failed: the site or the network prevented getting content
                 skipped: webharvest chose not to process the page
    http_status  null without an HTTP response
    file         the page's Markdown file in DIR; null unless harvested
    diagnostics  coded facts about the page; "detail" is free text
  <slug>.md      one per harvested page: a YAML frontmatter, then the Markdown
                 of the page's main content. <slug> is final_url's host, path
                 and query in lower case, other characters as "-", cut to
                 {SLUG_MAX_CHARS} characters, with "-2", "-3"… when taken.
                 A page from the Wayback Machine takes the slug of its
                 final_url, or of its url without a response from the site.
                 Frontmatter fields, in order: url, final_url, http_status,
                 fetched_at (UTC, ISO 8601), wayback_url and captured_at
                 (only on a page from the Wayback Machine: the capture it
                 came from and when that capture was made, in UTC), title,
                 author, date_published, date_modified (ISO 8601: a date-time
                 with its offset when the page gives one, else YYYY-MM-DD),
                 language, extractor (the stages used; informative, not
                 stable), diagnostics (the codes), webharvest_version. A
                 field that was not found is omitted. In the Markdown, an
                 empty table cell or icon whose class reads as a check mark
                 or a cross is written as {YES} or {NO}.
                 A text page is kept as served instead: see
                 `webharvest help text-pages`.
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
  DIR must be missing or empty: a harvest refuses a DIR that holds anything,
  hidden files included, so that manifest.json describes every file in it.

stdout: a summary, one line per page: failed, then harvested with diagnostics,
then harvested, then skipped. At most {MAX_PAGE_LINES} page lines, failed and requested
pages first; discovered URLs skipped for the same reason share a line. The
last line gives the totals and the manifest's path."""


_DIAGNOSTICS = """\
diagnostics (code, outcome, meaning):
  dns_error                 failed     the host name does not resolve
  connect_timeout           failed     no connection within the time limit
  read_timeout              failed     the server stopped sending data, or the
                                       whole response took too long
  connection_error          failed     refused, reset, closed, a redirect loop…
  tls_error                 failed     the TLS handshake or certificate failed
  http_error                failed     a 4xx/5xx status, in http_status;
                                       detail has the reason and Retry-After
                                       when sent
  challenge                 failed     a WAF or anti-bot block, whatever the
                                       status; detail names the vendor
  render_error              failed     Chrome did not load the page within
                            or         the time limit, or failed; detail says
                            harvested  how (harvested: see below)
  no_content                failed     no text could be extracted from the page
  wayback_unavailable       failed     with --wayback, the Wayback Machine gave
                                       no capture to harvest; detail says why:
                                       "no capture in the Wayback Machine", or
                                       the step and the code that failed
                                       ("archive.org lookup: http_error: …")
  robots_disallowed         skipped    the site's robots.txt forbids the page,
                                       or answered a 5xx status, which forbids
                                       the whole site; the page is not fetched
  unsupported_content_type  skipped    neither HTML nor text (a PDF says "PDF,
                                       not processed"); a text type with a
                                       binary body says "<type>, binary body,
                                       not processed"; in a crawl, a link to a
                                       document, not fetched, says "<type> by
                                       its extension, not fetched"
  max_pages_reached         skipped    in a crawl, discovered after --max-pages
                                       pages were fetched; not fetched
  duplicate                 skipped    in a crawl, a discovered URL that ended
                                       at the final URL of a page harvested
                                       earlier; detail names that page's url
  image_download_failed     harvested  an image could not be saved and keeps its
                                       URL; detail says how many and why
  suspected_loss            harvested  the Markdown may miss part of the page's
                                       main content; detail lists the failed
                                       checks: "text coverage 0.64" (the
                                       share of its words in the Markdown),
                                       and counts of h1-h6, li, img, tr and
                                       pre, page→Markdown ("li 123→22")
  rendered                  harvested  the page was loaded in Chrome; detail
                                       says why (the signals that fired, or
                                       --render always) and what ended the
                                       wait for the page to settle
  render_unavailable        harvested  the page was due a render and no Chrome
                            or failed  could run; detail says why (see below)
  wayback                   harvested  the content is the page's latest capture
                                       in the Wayback Machine (see below);
                                       detail has its date and URL
A rendered page's content, final_url and http_status are the render's. With
--render always, a page Chrome cannot render fails: render_unavailable if
Chrome cannot start, else the code a plain fetch would give (dns_error,
http_error, challenge…), Chrome's net::ERR_… text as detail; final_url and
http_status are empty unless Chrome got a response. Under --render auto, a
page Chrome cannot render, or whose render has no text, keeps its static
content with render_unavailable, or render_error whose detail starts with the
code it had ("dns_error: …", "no_content: …"), and fails only if that content
is empty.
A 429 or 503 whose Retry-After asks for a short wait is tried once more after
it; if that fails too, the detail ends "; retried once after <N> s". A site
whose robots.txt cannot be fetched, or answers with a challenge, fails each
of its pages with that code, the detail starting "robots.txt: ", without
fetching them.
With --wayback, a page that fails, or that robots.txt forbids, is looked up in
the Wayback Machine, and its latest capture is harvested as it was archived,
without the Wayback Machine's banner. The page keeps its own diagnostics,
final_url and http_status, which describe the live site, then gets wayback;
its frontmatter adds wayback_url and captured_at. Its relative and
root-relative links and images stay in the Wayback Machine, as
https://web.archive.org/web/<moment>id_/<URL on the site>, and absolute ones
point to the live site. A capture is never rendered. Without a capture, or
with one that cannot be harvested, the page fails with wayback_unavailable
after its own diagnostics. Requests to archive.org are spaced apart on their
own."""


_TEXT_PAGES = """\
text pages:
A text page (text/plain, text/markdown and text/x-markdown) is kept as served,
not extracted: only its line endings become LF and it ends with one newline;
its own leading YAML frontmatter is kept in a ```yaml code block, and gives the
title, else its first "# " heading does, its text as written, Markdown
included, when only blank and quoted (">") lines come before it; its extractor
is passthrough(<type>). Its relative links stay relative to final_url, and its
images stay as written: --download-images does not apply to text pages."""


TOPICS = (
    Topic(
        name="output",
        when_to_read="to read manifest.json or a page's .md file",
        text=_OUTPUT,
    ),
    Topic(
        name="diagnostics",
        when_to_read="when a page is not harvested, or has diagnostics",
        text=_DIAGNOSTICS,
    ),
    Topic(
        name="text-pages",
        when_to_read="when a page's extractor is passthrough(…)",
        text=_TEXT_PAGES,
    ),
)


def find_topic(name: str) -> Topic | None:
    """The topic called ``name``, or None when there is none."""
    return next((topic for topic in TOPICS if topic.name == name), None)
