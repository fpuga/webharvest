"""URL resolution as RFC 3986 (§5.2) and browsers do it.

``urllib.parse.urljoin`` and httpx's ``URL.join`` both drop empty path
segments, which breaks a Wayback path, ``/web/<time>id_/https://host/page``:
the URL it embeds loses the ``//`` after its scheme.
"""

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class _Components:
    """A URL's five components (RFC 3986, §3).

    Unlike ``urlsplit``, an absent query or fragment is ``None`` and an empty
    one is ``""``: RFC 3986 keeps the ``?`` or ``#`` of an empty one.
    """

    scheme: str
    netloc: str
    path: str
    query: str | None
    fragment: str | None

    def __str__(self) -> str:
        url = f"{self.scheme}://{self.netloc}{self.path}"
        if self.query is not None:
            url += f"?{self.query}"
        if self.fragment is not None:
            url += f"#{self.fragment}"
        return url


def resolve(base: str, url: str) -> str:
    """``url`` resolved against the absolute URL ``base``.

    It keeps empty path segments, so a Wayback path keeps the URL it embeds,
    and an empty query or fragment (``?``, ``#``). An absolute ``url`` is kept
    as it is. Raises ``ValueError`` for a URL that ``urlsplit`` cannot parse.
    """
    ref = _split(url)
    if ref.scheme:
        return url
    base_parts = _split(base)
    if ref.netloc:
        netloc, path, query = ref.netloc, _remove_dots(ref.path), ref.query
    else:
        netloc, path = base_parts.netloc, _path(base_parts, ref.path)
        query = base_parts.query if not ref.path and ref.query is None else ref.query
    return str(_Components(base_parts.scheme, netloc, path, query, ref.fragment))


def _split(url: str) -> _Components:
    parts = urlsplit(url)
    before_fragment, has_fragment, _ = url.partition("#")
    return _Components(
        scheme=parts.scheme,
        netloc=parts.netloc,
        path=parts.path,
        query=parts.query if "?" in before_fragment else None,
        fragment=parts.fragment if has_fragment else None,
    )


def _path(base: _Components, path: str) -> str:
    """The path of a reference without a host, ``path``, against ``base``."""
    if not path:
        return base.path
    return _remove_dots(path if path.startswith("/") else _merge(base, path))


def _merge(base: _Components, path: str) -> str:
    """A relative ``path`` appended to ``base``'s path without its last segment."""
    if base.netloc and not base.path:
        return f"/{path}"
    return base.path[: base.path.rfind("/") + 1] + path


def _remove_dots(path: str) -> str:
    """``path`` without its ``.`` and ``..`` segments (RFC 3986, §5.2.4)."""
    segments = path.split("/")
    kept: list[str] = []
    for index, segment in enumerate(segments):
        if segment in {".", ".."}:
            if segment == ".." and len(kept) > 1:
                kept.pop()
            if index == len(segments) - 1:
                kept.append("")  # "a/." and "a/.." name a directory
            continue
        kept.append(segment)
    return "/".join(kept)
