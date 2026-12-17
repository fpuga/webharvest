"""The metadata reader: what a page declares about itself (ticket 06, §6).

For each field the first source that has it wins: JSON-LD of an article node,
then ``<meta>`` (or ``itemprop``) tags, then the page itself inside its main
content. ``date_modified`` is never guessed from the page: a page that does not
declare it has none. It reads the untouched tree, before the pre-pass.
"""

import json
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from lxml import html as lxml_html

from webharvest.dom import Dom
from webharvest.main_content import MainContent


ARTICLE_TYPES = frozenset(
    {
        "Article",
        "BlogPosting",
        "NewsArticle",
        "TechArticle",
        "ScholarlyArticle",
        "Report",
    }
)
META_TITLE = ("//meta[@property='og:title']",)
META_AUTHOR = ("//meta[@name='author']", "//meta[@property='article:author']")
META_PUBLISHED = (
    "//meta[@property='article:published_time']",
    "//*[@itemprop='datePublished']",
)
META_MODIFIED = (
    "//meta[@property='article:modified_time']",
    "//meta[@property='og:updated_time']",
    "//*[@itemprop='dateModified']",
)
HUMAN_DATE_FORMATS = ("%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%B %d %Y")
"""``strptime`` formats of the human-readable dates ``iso_date`` reads.

``%B`` and ``%b`` are English month names: Python's ``C`` locale, which
webharvest never changes.
"""
ZERO = timedelta(0)


@dataclass(frozen=True)
class Metadata:
    """What the page declares; ``None`` for a field it does not.

    Dates are ISO 8601, as ``iso_date`` writes them. ``Metadata()`` is a page
    that declares nothing.
    """

    title: str | None = None
    author: str | None = None
    date_published: str | None = None
    date_modified: str | None = None
    language: str | None = None


def read_metadata(dom: Dom, main_content: MainContent) -> Metadata:
    """The page's metadata, read from ``dom``'s tree, which it leaves unchanged.

    The byline and ``<time>`` are looked for in the region ``main_content``
    selects on that tree. A value that is empty, or not a date for a date field,
    does not count: the next one is tried.
    """
    tree = dom.root
    articles = list(_article_nodes(tree))
    region = main_content.select(dom).elements
    return Metadata(
        title=(
            _first_accepted(_json_ld_values(articles, "headline"), _json_ld_text)
            or _first_accepted(_meta_values(tree, META_TITLE), _collapse)
            or _title_element(tree)
        ),
        author=(
            _first_accepted(_json_ld_values(articles, "author"), _json_ld_names)
            or _first_accepted(_meta_values(tree, META_AUTHOR), _meta_name)
            or _first_accepted(_found(region, ".//a[@href]"), _author_link_name)
        ),
        date_published=(
            _first_accepted(_json_ld_values(articles, "datePublished"), _json_ld_date)
            or _first_accepted(_meta_values(tree, META_PUBLISHED), iso_date)
            or _first_accepted(_found(region, ".//time[@datetime]"), _time_date)
        ),
        date_modified=(
            _first_accepted(_json_ld_values(articles, "dateModified"), _json_ld_date)
            or _first_accepted(_meta_values(tree, META_MODIFIED), iso_date)
        ),
        language=_collapse(tree.get("lang", "")),
    )


def _first_accepted[T](
    candidates: Iterable[T], read: Callable[[T], str | None]
) -> str | None:
    """The first value ``read`` gives for ``candidates``, in order, that is not ``None``."""
    for candidate in candidates:
        if value := read(candidate):
            return value
    return None


def iso_date(text: str) -> str | None:
    """``text`` as an ISO 8601 date, or ``None`` when it is not a date.

    A date-time with an offset keeps it, to the second, with ``Z`` for UTC;
    anything else gives ``YYYY-MM-DD``. Besides ISO 8601, only unambiguous
    human-readable forms are read: the month as an English word and a 4-digit
    year (``HUMAN_DATE_FORMATS``), never ``03/04/2025``.
    """
    text = text.strip()
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return _human_date(text)
    if moment.tzinfo is None:
        return moment.date().isoformat()
    written = moment.replace(microsecond=0).isoformat()
    return (
        written.removesuffix("+00:00") + "Z" if moment.utcoffset() == ZERO else written
    )


def _human_date(text: str) -> str | None:
    for date_format in HUMAN_DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).date().isoformat()
        except ValueError:
            continue
    return None


def _json_ld_nodes(tree: lxml_html.HtmlElement) -> Iterator[dict]:
    """Every object in the page's JSON-LD blocks, ``@graph`` members included."""
    for script in tree.xpath("//script[@type='application/ld+json']"):
        try:
            data = json.loads(script.text_content(), strict=False)
        except json.JSONDecodeError:
            continue
        yield from _objects(data)


def _objects(data: object) -> Iterator[dict]:
    if isinstance(data, list):
        for item in data:
            yield from _objects(item)
    elif isinstance(data, dict):
        yield data
        yield from _objects(data.get("@graph", []))


def _article_nodes(tree: lxml_html.HtmlElement) -> Iterator[dict]:
    """Article-like nodes, with ``@id`` references resolved against every node."""
    nodes = list(_json_ld_nodes(tree))
    by_id = {node["@id"]: node for node in nodes if isinstance(node.get("@id"), str)}
    for node in nodes:
        types = node.get("@type", [])
        types = [types] if isinstance(types, str) else types
        if ARTICLE_TYPES & set(types):
            yield {key: _resolve(value, by_id) for key, value in node.items()}


def _resolve(value: object, by_id: dict[str, dict]) -> object:
    """A ``{"@id": …}`` reference replaced by the node it names, in lists too."""
    if isinstance(value, list):
        return [_resolve(item, by_id) for item in value]
    if isinstance(value, dict) and set(value) == {"@id"}:
        return by_id.get(value["@id"], value)
    return value


def _json_ld_values(articles: list[dict], key: str) -> Iterator[object]:
    """The value of ``key`` in each of ``articles``; ``None`` where it is missing."""
    return (article.get(key) for article in articles)


def _json_ld_names(value: object) -> str | None:
    """A Person/Organization, a string or a list of them, as comma-joined names."""
    items = value if isinstance(value, list) else [value]
    names = [
        item.get("name", "") if isinstance(item, dict) else item
        for item in items
        if isinstance(item, dict | str)
    ]
    return (
        ", ".join(
            name.strip() for name in names if isinstance(name, str) and name.strip()
        )
        or None
    )


def _json_ld_text(value: object) -> str | None:
    return _collapse(value) if isinstance(value, str) else None


def _json_ld_date(value: object) -> str | None:
    return iso_date(value) if isinstance(value, str) else None


def _collapse(text: str) -> str | None:
    """``text`` with its whitespace runs as one space; ``None`` when empty."""
    return " ".join(text.split()) or None


def _title_element(tree: lxml_html.HtmlElement) -> str | None:
    """The document's ``<title>``, the one in its head: an SVG's has its own."""
    titles = tree.xpath("/html/head/title")
    return _collapse(titles[0].text_content()) if titles else None


def _meta_name(text: str) -> str | None:
    """A ``<meta>`` author as a person's or organisation's name: not empty, not a URL."""
    text = text.strip()
    return text if text and not _is_url(text) else None


def _is_url(text: str) -> bool:
    return urlsplit(text).scheme in {"http", "https"}


def _meta_values(tree: lxml_html.HtmlElement, paths: tuple[str, ...]) -> Iterator[str]:
    """The ``content`` (or ``datetime``) of each element ``paths`` find, in their order."""
    for element in _found((tree,), *paths):
        yield element.get("content") or element.get("datetime") or ""


def _found(
    elements: Iterable[lxml_html.HtmlElement], *paths: str
) -> Iterator[lxml_html.HtmlElement]:
    """What each of ``paths`` finds, in order, in each of ``elements``, in order."""
    for path in paths:
        for element in elements:
            yield from element.xpath(path)


def _author_link_name(link: lxml_html.HtmlElement) -> str | None:
    """The text of a ``rel=author`` link, or of a link to an ``/author/`` path."""
    if not _is_author_link(link):
        return None
    return _collapse(link.text_content())


def _is_author_link(link: lxml_html.HtmlElement) -> bool:
    rel = link.get("rel", "").split()
    return "author" in rel or "/author/" in urlsplit(link.get("href", "")).path


def _time_date(time: lxml_html.HtmlElement) -> str | None:
    return iso_date(time.get("datetime", ""))
