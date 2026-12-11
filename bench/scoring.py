"""Score an extraction against a case's ``expect`` block.

The matching rules are the ones in ``corpus/README.md`` ("expect keys and
matching rules"); this module is their only implementation. One function per
key, each returning one ``Assertion`` per expected item. Pure functions: no I/O.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from urllib.parse import unquote, urldefrag, urljoin

from bench.model import Extraction


PASS = "pass"  # noqa: S105  (an outcome, not a password)
FAIL = "fail"
NOT_APPLICABLE = "n/a"

ASCII_WHITESPACE = re.compile(r"[ \t\n\r\f\v]+")
BACKSLASH_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")

# ![alt](src "title"): alt may hold escaped brackets; src has no spaces unless <…>.
IMAGE = re.compile(r"!\[((?:\\.|[^\]\\])*)\]\(\s*<?([^)\s>]*)>?(?:\s+\"[^\"]*\")?\s*\)")
# [text](href "title"), not preceded by "!"; text may nest one level of brackets (an image).
LINK = re.compile(
    r"(?<!!)\[((?:\\.|\[(?:\\.|[^\]\\])*\]\([^)]*\)|[^\[\]\\])*)\]\(\s*<?([^)\s>]*)>?(?:\s+\"[^\"]*\")?\s*\)"
)
AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")
HTML_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
HTML_ATTR = re.compile(r"""\b(alt|src)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\n`]*)$", re.MULTILINE)
TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")

YES_WORDS = {"✓", "✔", "☑", "✅", "yes", "true", "x", "included"}
NO_WORDS = {"✗", "✘", "✕", "❌", "no", "false", "—", "\u2013", "-", "none"}
YES_IMAGE = re.compile(r"yes|check|tick|bullet", re.IGNORECASE)
NO_IMAGE = re.compile(r"(^|[^a-z])no([^a-z]|$)|none|cross", re.IGNORECASE)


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


def plain(text: str) -> str:
    """Plain matching: drop Markdown backslash escapes, collapse ASCII whitespace."""
    return ASCII_WHITESPACE.sub(" ", BACKSLASH_ESCAPE.sub(r"\1", text))


def score(expect: dict, extraction: Extraction, page_url: str) -> list[Assertion]:
    """Score every key of ``expect``, in the order of ``SCORERS``."""
    assertions: list[Assertion] = []
    for key, scorer in SCORERS.items():
        if key in expect:
            assertions.extend(scorer(key, expect[key], extraction, page_url))
    return assertions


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
    return unquote(urljoin(page_url, url.strip()))


def _images(
    key: str, wanted: list[dict], extraction: Extraction, page_url: str
) -> Iterator[Assertion]:
    found = [
        (plain(alt).strip(), _resolve(src, page_url))
        for alt, src in IMAGE.findall(extraction.markdown)
    ]
    for image in wanted:
        src = _resolve(image["src"], page_url)
        alt = image.get("alt", "")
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
        (plain(text).strip(), _resolve(href, page_url))
        for text, href in LINK.findall(markdown)
    ]
    found += [(href, _resolve(href, page_url)) for href in AUTOLINK.findall(markdown)]
    for link in wanted:
        href = _resolve(link["href"], page_url)
        texts = [t for t, h in found if h == href]
        text = link.get("text")
        ok = bool(texts) and (text is None or plain(text) in texts)
        detail = (
            ""
            if ok
            else ("href found with another text" if texts else "no link to that href")
        )
        yield Assertion(key, link["href"], _outcome(ok), detail)


def _fenced_blocks(markdown: str) -> list[tuple[str, str]]:
    """Return ``(info string, content)`` for every fenced code block."""
    blocks: list[tuple[str, str]] = []
    position = 0
    while opening := FENCE.search(markdown, position):
        fence, info = opening.group(1), opening.group(2).strip()
        closing = re.compile(
            rf"^ {{0,3}}{fence[0]}{{{len(fence)},}}[ \t]*$", re.MULTILINE
        )
        end = closing.search(markdown, opening.end())
        content_end = end.start() if end else len(markdown)
        blocks.append((info, markdown[opening.end() : content_end]))
        position = end.end() if end else len(markdown)
    return blocks


def _code_blocks(
    key: str, wanted: list[dict], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    blocks = [
        (info.split()[0] if info else "", plain(content))
        for info, content in _fenced_blocks(extraction.markdown)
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


def _metadata_detail(field: str, reported: str) -> str:
    """A reported date is a short fact; a reported author is page text, not quoted."""
    if not reported:
        return "not reported"
    return (
        "reported another value" if field == "author" else f"reported {reported[:10]}"
    )


def _metadata(
    key: str, wanted: dict[str, str], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    for field, value in wanted.items():
        if extraction.metadata is None:
            yield Assertion(key, field, NOT_APPLICABLE)
            continue
        reported = (extraction.metadata.get(field) or "").strip()
        ok = value in reported if field == "author" else reported[:10] == value
        yield Assertion(
            key, field, _outcome(ok), "" if ok else _metadata_detail(field, reported)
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
    for kind, target in targets:
        if kind == "min_pages":
            ok = len(pages) >= int(target)
            detail = "" if ok else f"{len(pages)} pages"
        else:
            ok = (_page_key(target) in pages) == (kind == "must_include")
            detail = ""
        yield Assertion(key, f"{kind} {target}", _outcome(ok), detail)


# ---------------------------------------------------------------- matrix rows


def _visible(text: str) -> str:
    """Text of a Markdown fragment as a reader sees it: link text, no emphasis."""
    text = LINK.sub(lambda m: m.group(1), text)
    text = re.sub(r"(\*\*|__|\*|`)", "", text)
    return plain(text).strip()


def _image_words(fragment: str) -> list[str]:
    """Alt text and file name of every Markdown or HTML image in ``fragment``."""
    words = [f"{alt} {src.rsplit('/', 1)[-1]}" for alt, src in IMAGE.findall(fragment)]
    for tag in HTML_IMG.findall(fragment):
        attributes = {name.lower(): a or b for name, a, b in HTML_ATTR.findall(tag)}
        words.append(
            f"{attributes.get('alt', '')} {attributes.get('src', '').rsplit('/', 1)[-1]}"
        )
    return words


def _marker(cell: str) -> str:
    """Classify a cell as ``yes``, ``no`` or ``other``."""
    images = _image_words(cell)
    text = HTML_IMG.sub("", IMAGE.sub("", cell))
    text = re.sub(r"<[^>]+>", "", text).replace("\\", "")
    text = _visible(text).lower()
    image_values = {
        "yes" if YES_IMAGE.search(w) else "no" if NO_IMAGE.search(w) else "other"
        for w in images
    }
    if text in YES_WORDS and not images:
        return "yes"
    if not text and image_values == {"yes"}:
        return "yes"
    if (not text or text in NO_WORDS) and image_values <= {"no"}:
        return "no"
    return "other"


def _split_row(line: str) -> list[str]:
    stripped = line.strip()
    stripped = stripped.removeprefix("|")
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", stripped)]


def _tables(lines: list[str]) -> Iterator[tuple[int, list[str], list[int]]]:
    """Yield ``(header line index, header cells, body line indexes)`` per GFM table."""
    index = 0
    while index < len(lines) - 1:
        if "|" in lines[index] and TABLE_SEPARATOR.match(lines[index + 1]):
            body = index + 2
            while body < len(lines) and "|" in lines[body] and lines[body].strip():
                body += 1
            yield index, _split_row(lines[index]), list(range(index + 2, body))
            index = body
        else:
            index += 1


def _column_index(header: list[str], column: str, taken: set[int]) -> int | None:
    names = [_visible(cell) for cell in header]
    for index, name in enumerate(names):
        if index not in taken and name == column:
            return index
    word = re.compile(rf"(?<![\w]){re.escape(column)}(?![\w])")
    for index, name in enumerate(names):
        if index not in taken and word.search(name):
            return index
    return None


def _label_cell(cells: list[str]) -> str:
    """The first cell with text: layout cells holding only icons come before it."""
    texts = (_visible(HTML_IMG.sub("", IMAGE.sub("", cell))) for cell in cells)
    return next((text for text in texts if text), "")


def _row_in_table(
    lines: list[str], row: dict
) -> tuple[int, Callable[[], tuple[list[str], str]]] | None:
    """Find the first table row with the label; return its line and a cell reader."""
    for _, header, body in _tables(lines):
        for position, line_index in enumerate(body):
            cells = _split_row(lines[line_index])
            if row["label"] in _label_cell(cells):
                above = [_split_row(lines[i]) for i in body[:position]]
                headers = [*reversed(above), header]
                return line_index, lambda h=headers, c=cells: _cells_by_headers(
                    h, c, row["columns"]
                )
    return None


def _cells_by_headers(
    headers: list[list[str]], cells: list[str], columns: list[str]
) -> tuple[list[str], str]:
    """Read the cells under the nearest row above that names every column.

    Tables with grouped headers (ApexSQL: vendor, then edition) name the columns
    in a body row; the GFM header row is the last candidate.
    """
    problem = ""
    for header in headers:
        values, problem = _cells_by_header(header, cells, columns)
        if not problem:
            return values, ""
    return [], problem


def _cells_by_header(
    header: list[str], cells: list[str], columns: list[str]
) -> tuple[list[str], str]:
    taken: set[int] = set()
    values: list[str] = []
    for column in columns:
        index = _column_index(header, column, taken)
        if index is None:
            return [], f"column {column} not in the table header"
        taken.add(index)
        values.append(cells[index] if index < len(cells) else "")
    return values, ""


def _row_on_lines(
    lines: list[str], row: dict
) -> tuple[int, Callable[[], tuple[list[str], str]]] | None:
    """Find the first non-table line starting with the label (div grids, card layouts)."""
    for index, line in enumerate(lines):
        text = _visible(re.sub(r"^\s*([#>*+-]+|\d+\.)\s+", "", line))
        if "|" not in line and text.startswith(row["label"]):
            return index, lambda i=index: _markers_after(
                lines, i, row["label"], len(row["columns"])
            )
    return None


def _markers_after(
    lines: list[str], index: int, label: str, count: int
) -> tuple[list[str], str]:
    """Read ``count`` marker cells after the label: on its line, then on the next lines.

    Without a header, cells are read in the order of ``columns``, which is the
    page's column order.
    """
    line = _visible(lines[index])
    rest = line[line.find(label) + len(label) :] if label in line else ""
    cells = [token for token in re.split(r"\s{2,}|\t", rest) if token.strip()]
    for line in lines[index + 1 :]:
        if len(cells) >= count:
            break
        if not line.strip():
            continue
        if _marker(line) == "other":
            break
        cells.append(line)
    cells += [""] * (count - len(cells))
    return cells[:count], ""


def _expected_marker(value: object) -> str:
    """``yes``/``no`` from the manifest, which PyYAML reads as booleans (YAML 1.1)."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value).lower()


def _rows(
    key: str, wanted: list[dict], extraction: Extraction, _url: str
) -> Iterator[Assertion]:
    lines = extraction.markdown.splitlines()
    for row in wanted:
        found = [
            hit for hit in (_row_in_table(lines, row), _row_on_lines(lines, row)) if hit
        ]
        if not found:
            yield Assertion(key, row["label"], FAIL, "row not found")
            continue
        _, read_cells = min(found, key=lambda hit: hit[0])
        cells, problem = read_cells()
        if problem:
            yield Assertion(key, row["label"], FAIL, problem)
            continue
        got = [_marker(cell) for cell in cells]
        wanted_values = [_expected_marker(value) for value in row["values"]]
        wrong = [
            f"{column}: got {value}, want {want}"
            for column, value, want in zip(
                row["columns"], got, wanted_values, strict=True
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
