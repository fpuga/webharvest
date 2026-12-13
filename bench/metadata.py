"""Metadata reader prototype: author and dates from what the page declares (ticket 06).

For each field the first source that has it wins: JSON-LD of an article node,
then ``<meta>`` (or ``itemprop``) tags, then the page itself inside the
selector scope. ``date_modified`` is never guessed from the page: a page that
does not declare it has none. The real reader is built in the implementation
slices, from the original DOM.
"""

import json
from collections.abc import Iterator
from urllib.parse import urlsplit

from lxml import html as lxml_html

from bench.scope import scope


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
UTF8_PARSER = lxml_html.HTMLParser(encoding="utf-8")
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


def read_metadata(html: str) -> dict[str, str]:
    """``author``, ``date_published`` and ``date_modified``; ``""`` when not found."""
    try:
        tree = lxml_html.document_fromstring(html.encode(), parser=UTF8_PARSER)
    except lxml_html.etree.ParserError:
        return {"author": "", "date_published": "", "date_modified": ""}
    articles = list(_article_nodes(tree))
    in_scope = _scope_tree(html)
    author = (
        _json_ld(articles, "author", _names)
        or _meta(tree, META_AUTHOR, url_allowed=False)
        or _byline(in_scope)
    )
    published = (
        _json_ld(articles, "datePublished", _text)
        or _meta(tree, META_PUBLISHED)
        or _first_time(in_scope)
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


def _scope_tree(html: str) -> lxml_html.HtmlElement | None:
    fragment = scope(html)
    if not fragment:
        return None
    return lxml_html.fragment_fromstring(fragment, create_parent="div")


def _byline(in_scope: lxml_html.HtmlElement | None) -> str:
    """The text of the first ``rel=author`` link, or link to an ``/author/`` path."""
    if in_scope is None:
        return ""
    for link in in_scope.xpath(".//a[@href]"):
        name = " ".join(link.text_content().split())
        if name and _is_author_link(link):
            return name
    return ""


def _is_author_link(link: lxml_html.HtmlElement) -> bool:
    rel = link.get("rel", "").split()
    return "author" in rel or "/author/" in urlsplit(link.get("href", "")).path


def _first_time(in_scope: lxml_html.HtmlElement | None) -> str:
    if in_scope is None:
        return ""
    for element in in_scope.xpath(".//time[@datetime]"):
        if value := element.get("datetime", "").strip():
            return value
    return ""
