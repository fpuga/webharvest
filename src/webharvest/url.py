"""URLs: resolved as browsers do, inside a capture too, and normalised for a crawl.

``resolve`` follows RFC 3986 (§5.2), as browsers do: ``urllib.parse.urljoin``
and httpx's ``URL.join`` both drop empty path segments, which RFC 3986 keeps.

A page served from the Wayback Machine, ``/web/<time>id_/https://host/page``,
is the exception: a URL without a host in it resolves against the
archived URL and stays in the archive, as the Wayback Machine's own replay
writes its links. A browser would send a root-relative one to
``https://web.archive.org/<path>``, which serves nothing. ``CaptureUrl`` is
the shape of a capture's URL, for this module and for ``webharvest.wayback``.

``normalise`` gives the form a crawl compares URLs in.
"""

import re
from dataclasses import dataclass, replace
from urllib.parse import urlsplit


_PERCENT_ESCAPE = re.compile(r"%[0-9a-fA-F]{2}")
DEFAULT_PORTS = {"http": "80", "https": "443"}
_CAPTURE_URL = re.compile(
    r"\Ahttps?://web\.archive\.org/web/(\d{1,14})([a-z]{2}_)?/(https?://.+)\Z"
)


@dataclass(frozen=True)
class CaptureUrl:
    """A capture's URL: ``https://web.archive.org/web/<moment><flag>/<archived URL>``."""

    moment: str
    """Up to 14 digits of ``YYYYMMDDhhmmss``; the archive serves the nearest capture."""
    flag: str
    """How the archive serves it: ``""`` with its banner, ``"id_"`` as archived."""
    archived: str
    """The URL that was archived, scheme included."""

    @classmethod
    def parse(cls, url: str) -> CaptureUrl | None:
        """``url`` as a capture's URL; ``None`` for any other URL."""
        match = _CAPTURE_URL.match(url)
        return cls(match[1], match[2] or "", match[3]) if match else None

    def __str__(self) -> str:
        """The URL, over HTTPS whatever scheme it was parsed with."""
        return f"https://web.archive.org/web/{self.moment}{self.flag}/{self.archived}"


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

    It keeps empty path segments and an empty query or fragment (``?``,
    ``#``). An absolute ``url`` is kept as it is. Inside a capture, a ``url``
    without a host resolves against the archived URL, at the same moment and
    flag. Raises ``ValueError`` for a URL that ``urlsplit`` cannot parse.
    """
    ref = _split(url)
    if ref.scheme:
        return url
    if not ref.netloc and (capture := CaptureUrl.parse(base)):
        return str(replace(capture, archived=resolve(capture.archived, url)))
    base_parts = _split(base)
    if ref.netloc:
        netloc, path, query = ref.netloc, _remove_dots(ref.path), ref.query
    else:
        netloc, path = base_parts.netloc, _path(base_parts, ref.path)
        query = base_parts.query if not ref.path and ref.query is None else ref.query
    return str(_Components(base_parts.scheme, netloc, path, query, ref.fragment))


def normalise(url: str) -> str:
    """``url`` in the form two URLs of one resource share (RFC 3986, §6.2.2).

    Only what cannot change the resource: the fragment is dropped, the scheme
    and host are lower-cased, the scheme's default port is dropped, an empty
    path becomes ``/`` and percent-escapes are upper-cased. The query, the
    trailing slash and index files are kept as written. Dot segments are
    ``resolve``'s. Raises ``ValueError`` for a URL that ``urlsplit`` cannot
    parse.
    """
    parts = _split(url)
    scheme = parts.scheme.lower()
    return str(
        _Components(
            scheme=scheme,
            netloc=_normal_netloc(parts.netloc, DEFAULT_PORTS.get(scheme)),
            path=_upper_escapes(parts.path) or "/",
            query=None if parts.query is None else _upper_escapes(parts.query),
            fragment=None,
        )
    )


def _normal_netloc(netloc: str, default_port: str | None) -> str:
    """``netloc`` with its host lower-cased and without ``default_port``."""
    userinfo, at, hostport = netloc.rpartition("@")
    host, colon, port = hostport.rpartition(":")
    if not colon or "]" in port:  # no port; an IPv6 host's colons are inside []
        host, port = hostport, ""
    if port == default_port:
        port = ""
    return f"{userinfo}{at}{host.lower()}{':' if port else ''}{port}"


def _upper_escapes(text: str) -> str:
    return _PERCENT_ESCAPE.sub(lambda escape: escape[0].upper(), text)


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
