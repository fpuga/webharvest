"""Score an extraction against a case's ``expect`` block.

The matching rules are the ones in ``corpus/README.md`` ("expect keys and
matching rules"), implemented here with the Markdown syntax of
``bench/markdown.py`` and the row parser of ``bench/rows.py``. One function per
key, each returning one ``Assertion`` per expected item. Pure functions: no I/O.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from urllib.parse import unquote, urldefrag

from bench.markdown import AUTOLINK, fenced_blocks, images, links, plain, visible
from bench.model import Extraction
from bench.rows import read_row
from webharvest.url import resolve


PASS = "pass"  # noqa: S105  (an outcome, not a password)
FAIL = "fail"
NOT_APPLICABLE = "n/a"


@dataclass(frozen=True)
class Assertion:
    """The outcome of one expected item."""

    key: str
    target: str
    """The expected item, as written in the manifest (or a short label for it)."""
    outcome: str
    """``pass``, ``fail`` or ``n/a``."""
    detail: str = ""
    """Why it failed: manifest values and short structural facts only, never page text."""


def score(expect: dict, extraction: Extraction, page_url: str) -> list[Assertion]:
    """Score every key of ``expect``, in the order of ``SCORERS``."""
    assertions: list[Assertion] = []
    for key, scorer in SCORERS.items():
        if key in expect:
            assertions.extend(scorer(key, expect[key], extraction, page_url))
    return assertions


def not_applicable(expect: dict, page_url: str) -> list[Assertion]:
    """Every item of ``expect`` as ``n/a``: for a subject that cannot produce the case's output.

    The items are listed by scoring an empty extraction, so each keeps the
    ``target`` its scorer gives it; only the outcome is replaced.
    """
    return [
        replace(assertion, outcome=NOT_APPLICABLE, detail="")
        for assertion in score(expect, Extraction(markdown=""), page_url)
    ]


def _outcome(ok: bool) -> str:  # noqa: FBT001
    return PASS if ok else FAIL


def _contains(
    key: str, wanted: list[str], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    body = plain(extraction.markdown)
    for text in wanted:
        yield Assertion(key, text, _outcome(plain(text) in body))


def _not_contains(
    key: str, unwanted: list[str], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    body = plain(extraction.markdown)
    for text in unwanted:
        yield Assertion(key, text, _outcome(plain(text) not in body))


def _regex(
    key: str, patterns: list[str], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    for pattern in patterns:
        found = re.search(pattern, extraction.markdown, re.MULTILINE) is not None
        yield Assertion(key, pattern, _outcome(found == (key == "regex")))


def _resolve(url: str, page_url: str) -> str:
    return unquote(resolve(page_url, url.strip()))


def _images(
    key: str, wanted: list[dict], extraction: Extraction, page_url: str
) -> Iterator[Assertion]:
    found = [
        (plain(alt).strip(), _resolve(src, page_url))
        for alt, src in images(extraction.markdown)
    ]
    for image in wanted:
        src = _resolve(image["src"], page_url)
        alt = plain(image.get("alt", "")).strip()
        sources = [a for a, s in found if s == src]
        ok = bool(sources) and (not alt or alt in sources)
        detail = (
            ""
            if ok
            else ("src found with another alt" if sources else "no image with that src")
        )
        yield Assertion(key, image["src"], _outcome(ok), detail)


def _links(
    key: str, wanted: list[dict], extraction: Extraction, page_url: str
) -> Iterator[Assertion]:
    markdown = extraction.markdown
    found = [
        (visible(text), _resolve(href, page_url)) for text, href in links(markdown)
    ]
    found += [(href, _resolve(href, page_url)) for href in AUTOLINK.findall(markdown)]
    for link in wanted:
        href = _resolve(link["href"], page_url)
        texts = [t for t, h in found if h == href]
        text = link.get("text")
        ok = bool(texts) and (text is None or visible(text) in texts)
        detail = (
            ""
            if ok
            else ("href found with another text" if texts else "no link to that href")
        )
        yield Assertion(key, link["href"], _outcome(ok), detail)


def _code_blocks(
    key: str, wanted: list[dict], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    blocks = [
        (info.split()[0] if info else "", plain(content))
        for info, content in fenced_blocks(extraction.markdown)
    ]
    for block in wanted:
        lang = block.get("lang")
        holding = [
            info for info, content in blocks if plain(block["contains"]) in content
        ]
        ok = bool(holding) and (lang is None or lang in holding)
        if ok:
            detail = ""
        elif holding:
            detail = (
                f"in a block with language {holding[0] or '(none)'!r}, want {lang!r}"
            )
        else:
            detail = "no fenced block contains it"
        yield Assertion(key, block["contains"], _outcome(ok), detail)


def _same_text(value: str, reported: str) -> bool:
    return plain(reported) == plain(value)


def _within(value: str, reported: str) -> bool:
    return value in reported


def _same_day(value: str, reported: str) -> bool:
    return reported[:10] == value


def _not_quoted(_reported: str) -> str:
    return "reported another value"


def _day(reported: str) -> str:
    return f"reported {reported[:10]}"


METADATA_RULES: dict[str, tuple[Callable[[str, str], bool], Callable[[str], str]]] = {
    "title": (_same_text, _not_quoted),
    "author": (_within, _not_quoted),
    "date_published": (_same_day, _day),
    "date_modified": (_same_day, _day),
}
"""Each ``metadata`` field's rule (``corpus/README.md``) and what a failure says.

A reported date is a short fact; a reported title or author is page text, never
quoted. ``""`` expects no title.
"""


def _metadata(
    key: str, wanted: dict[str, str], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    for field, value in wanted.items():
        if extraction.metadata is None or field not in extraction.metadata:
            yield Assertion(key, field, NOT_APPLICABLE)
            continue
        reported = (extraction.metadata.get(field) or "").strip()
        matches, detail = METADATA_RULES[field]
        if matches(value, reported):
            yield Assertion(key, field, PASS)
        else:
            yield Assertion(
                key, field, FAIL, detail(reported) if reported else "not reported"
            )


def _diagnostic(
    key: str, code: str, extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    if extraction.diagnostics is None:
        yield Assertion(key, code, NOT_APPLICABLE)
        return
    reported = code in extraction.diagnostics
    empty = not extraction.markdown.strip()
    detail = (
        ""
        if reported and empty
        else ("content was harvested" if reported else "not reported")
    )
    yield Assertion(key, code, _outcome(reported and empty), detail)


def _diagnostics(
    key: str, codes: list[str], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    for code in codes:
        if extraction.diagnostics is None:
            yield Assertion(key, code, NOT_APPLICABLE)
        else:
            yield Assertion(key, code, _outcome(code in extraction.diagnostics))


def _diagnostics_for(
    key: str, wanted: dict[str, str], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    for url, code in wanted.items():
        if extraction.url_diagnostics is None:
            yield Assertion(key, f"{url} {code}", NOT_APPLICABLE)
        else:
            yield Assertion(
                key,
                f"{url} {code}",
                _outcome(code in extraction.url_diagnostics.get(url, ())),
            )


def _no_content_from(
    key: str, texts: list[str], extraction: Extraction, page_url: str
) -> Iterator[Assertion]:
    yield from _not_contains(key, texts, extraction, page_url)


def _page_key(url: str) -> str:
    return unquote(urldefrag(url).url)


def _discovery(
    key: str, wanted: dict, extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    targets = [
        ("min_pages", str(wanted["min_pages"])),
        *(("must_include", url) for url in wanted.get("must_include", [])),
        *(("must_exclude", url) for url in wanted.get("must_exclude", [])),
    ]
    if extraction.pages is None:
        for kind, target in targets:
            yield Assertion(key, f"{kind} {target}", NOT_APPLICABLE)
        return
    pages = {_page_key(url) for url in extraction.pages}
    recorded = pages | {_page_key(url) for url in extraction.url_diagnostics or {}}
    for kind, target in targets:
        ok, detail = _discovered(kind, target, pages, recorded)
        yield Assertion(key, f"{kind} {target}", _outcome(ok), detail)


def _discovered(
    kind: str, target: str, pages: set[str], recorded: set[str]
) -> tuple[bool, str]:
    """Whether one ``discovery`` item holds, and why not.

    ``min_pages`` and ``must_include`` count the harvested ``pages``;
    ``must_exclude`` fails on any URL the crawl ``recorded``, whatever its
    outcome.
    """
    if kind == "min_pages":
        ok = len(pages) >= int(target)
        return ok, "" if ok else f"{len(pages)} pages"
    if kind == "must_include":
        return _page_key(target) in pages, ""
    if _page_key(target) not in recorded:
        return True, ""
    return False, "" if _page_key(target) in pages else "recorded, not harvested"


def _expected_marker(value: object) -> str:
    """``yes``/``no`` from the manifest, which PyYAML reads as booleans (YAML 1.1)."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value).lower()


def _rows(
    key: str, wanted: list[dict], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    for row in wanted:
        reading = read_row(extraction.markdown, row["label"], row["columns"])
        if reading.problem:
            yield Assertion(key, row["label"], FAIL, reading.problem)
            continue
        wanted_values = [_expected_marker(value) for value in row["values"]]
        wrong = [
            f"{column}: got {value}, want {want}"
            for column, value, want in zip(
                row["columns"], reading.markers, wanted_values, strict=True
            )
            if value != want
        ]
        yield Assertion(key, row["label"], _outcome(not wrong), "; ".join(wrong))


SCORERS: dict[str, Callable[..., Iterator[Assertion]]] = {
    "contains": _contains,
    "not_contains": _not_contains,
    "regex": _regex,
    "not_regex": _regex,
    "images": _images,
    "links": _links,
    "code_blocks": _code_blocks,
    "rows": _rows,
    "metadata": _metadata,
    "diagnostic": _diagnostic,
    "diagnostics": _diagnostics,
    "diagnostics_for": _diagnostics_for,
    "no_content_from": _no_content_from,
    "discovery": _discovery,
}
