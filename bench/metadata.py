"""Metadata reader prototype: author and dates from what the page declares (ticket 06).

For each field the first source that has it wins: JSON-LD of an article node,
then ``<meta>`` (or ``itemprop``) tags, then the page itself inside
webharvest's main content. ``date_modified`` is never guessed from the page: a page that
does not declare it has none. The real reader is built in the implementation
slices, from the original DOM.
"""

import json
from collections.abc import Callable, Iterator
from urllib.parse import urlsplit

from lxml import html as lxml_html

from webharvest.dom import parse
from webharvest.main_content import DEFAULT_MAIN_CONTENT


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


def read_metadata(html: str, url: str) -> dict[str, str]:
    """``author``, ``date_published`` and ``date_modified``; ``""`` when not found.

    ``url`` is the page's final URL, as for ``webharvest.dom.parse``.
    """
    dom = parse(html, url)
    tree = dom.root
    articles = list(_article_nodes(tree))
    main_content = DEFAULT_MAIN_CONTENT.select(dom).elements
    author = (
        _json_ld(articles, "author", _names)
        or _meta(tree, META_AUTHOR, url_allowed=False)
        or _byline(main_content)
    )
    published = (
        _json_ld(articles, "datePublished", _text)
        or _meta(tree, META_PUBLISHED)
        or _first_time(main_content)
    )
    modified = _json_ld(articles, "dateModified", _text) or _meta(tree, META_MODIFIED)
    return {"author": author, "date_published": published, "date_modified": modified}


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


def _json_ld(articles: list[dict], key: str, read) -> str:
    for article in articles:
        if found := read(article.get(key)):
            return found
    return ""


def _names(value: object) -> str:
    """A Person/Organization, a string or a list of them, as comma-joined names."""
    items = value if isinstance(value, list) else [value]
    names = [
        item.get("name", "") if isinstance(item, dict) else item
        for item in items
        if isinstance(item, dict | str)
    ]
    return ", ".join(
        name.strip() for name in names if isinstance(name, str) and name.strip()
    )


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _is_url(text: str) -> bool:
    return urlsplit(text).scheme in {"http", "https"}


def _meta(
    tree: lxml_html.HtmlElement, paths: tuple[str, ...], *, url_allowed: bool = True
) -> str:
    """The first non-empty ``content`` (or ``datetime``) of the elements ``paths`` find."""
    for path in paths:
        for element in tree.xpath(path):
            value = (element.get("content") or element.get("datetime") or "").strip()
            if value and (url_allowed or not _is_url(value)):
                return value
    return ""


def _byline(main_content: tuple[lxml_html.HtmlElement, ...]) -> str:
    """The text of the first ``rel=author`` link, or link to an ``/author/`` path."""
    return _first_value(main_content, ".//a[@href]", _author_name)


def _author_name(link: lxml_html.HtmlElement) -> str:
    return " ".join(link.text_content().split()) if _is_author_link(link) else ""


def _is_author_link(link: lxml_html.HtmlElement) -> bool:
    rel = link.get("rel", "").split()
    return "author" in rel or "/author/" in urlsplit(link.get("href", "")).path


def _first_time(main_content: tuple[lxml_html.HtmlElement, ...]) -> str:
    return _first_value(
        main_content,
        ".//time[@datetime]",
        lambda time: time.get("datetime", "").strip(),
    )


def _first_value(
    elements: tuple[lxml_html.HtmlElement, ...],
    path: str,
    read: Callable[[lxml_html.HtmlElement], str],
) -> str:
    """The first non-empty ``read`` of what ``path`` finds in ``elements``, in order."""
    for element in elements:
        for found in element.xpath(path):
            if value := read(found):
                return value
    return ""
