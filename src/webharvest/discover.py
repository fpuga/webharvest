"""Discovery: the URLs a page links to, and those a sitemap lists (ticket 19).

What a crawl may visit next, as the page or the sitemap wrote it: the crawl's
``Frontier`` normalises each URL and decides whether it is visited.
"""

from dataclasses import dataclass
from xml.etree import ElementTree as ET

from webharvest.dom import Dom
from webharvest.manifest import Origin
from webharvest.url import resolve


DISCOVERABLE_SCHEMES = frozenset({"http", "https"})
_FRAMES = "//iframe[@src] | //frame[@src]"
_LINKS = "//a[@href]"


@dataclass(frozen=True)
class DiscoveredUrl:
    """A URL a crawl found by itself (``CONTEXT.md``), and where it found it."""

    url: str
    origin: Origin


@dataclass(frozen=True)
class SitemapUrls:
    """What one sitemap lists: pages (a ``<urlset>``) or sitemaps (an index)."""

    pages: tuple[str, ...]
    sitemaps: tuple[str, ...]


class SitemapError(Exception):
    """The body is not a sitemap; the message says what it is instead."""


def links(dom: Dom) -> tuple[DiscoveredUrl, ...]:
    """The frames' and iframes' ``src``, then the links' ``href``, in document order.

    Each resolved against ``dom.base_url`` as RFC 3986 says (``url.resolve``),
    and kept only when it is an http or https URL. Read before the pre-pass
    changes the tree, so the URLs are still as the page wrote them.
    """
    frames = _urls(dom, _FRAMES, "src", Origin.IFRAME)
    return (*frames, *_urls(dom, _LINKS, "href", Origin.LINK))


def sitemap_urls(body: bytes) -> SitemapUrls:
    """The URLs a sitemap (sitemaps.org's protocol) lists, in its order.

    The namespace is not required. Raises ``SitemapError`` for a body that is
    not XML, or whose root is neither ``<urlset>`` nor ``<sitemapindex>``.
    """
    try:
        # Python's expat (2.4.1 or later) refuses entity expansion attacks, and
        # ElementTree never loads an external entity: an undefined one is an error.
        root = ET.fromstring(body)  # noqa: S314
    except ET.ParseError:
        raise SitemapError("not XML") from None
    kind = _local_name(root.tag)
    if kind not in {"urlset", "sitemapindex"}:
        raise SitemapError(f"not a sitemap: <{kind}>")
    locs = tuple(
        text
        for entry in root
        for loc in entry
        if _local_name(loc.tag) == "loc" and (text := (loc.text or "").strip())
    )
    return (
        SitemapUrls(pages=locs, sitemaps=())
        if kind == "urlset"
        else (SitemapUrls(pages=(), sitemaps=locs))
    )


def _urls(
    dom: Dom, xpath: str, attribute: str, origin: Origin
) -> tuple[DiscoveredUrl, ...]:
    found = (
        _resolved(dom.base_url, element.get(attribute, ""))
        for element in dom.root.xpath(xpath)
    )
    return tuple(DiscoveredUrl(url, origin) for url in found if url is not None)


def _resolved(base: str, reference: str) -> str | None:
    """``reference`` resolved against ``base`` if it is an http(s) URL, else ``None``."""
    try:
        url = resolve(base, reference.strip())
    except ValueError:  # urlsplit refuses it, such as an unclosed IPv6 bracket
        return None
    scheme = url.partition(":")[0].lower()
    return url if scheme in DISCOVERABLE_SCHEMES else None


def _local_name(tag: str) -> str:
    """An element's name without its namespace: ``{…}urlset`` → ``urlset``."""
    return tag.rpartition("}")[2]
