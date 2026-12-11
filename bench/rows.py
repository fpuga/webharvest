"""Read a semantic matrix row from Markdown: the ``rows`` key's parser.

Finds a row by its label, in a GFM table or on a plain line (div grids), and
classifies the cells under the wanted columns as ``yes``, ``no`` or ``other``.
The rules are "Matrix rows" in ``corpus/README.md``. Pure functions: no I/O.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from bench.markdown import HTML_ATTR, HTML_IMG, IMAGE, images, visible


YES = "yes"
NO = "no"
OTHER = "other"

LIST_BULLET = re.compile(r"^\s*([*+-]|\d+[.)])\s+")
TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")

YES_WORDS = {"✓", "✔", "☑", "✅", "yes", "true", "x", "included"}
NO_WORDS = {"✗", "✘", "✕", "❌", "no", "false", "—", "\u2013", "-", "none"}
YES_IMAGE = re.compile(r"yes|check|tick|bullet", re.IGNORECASE)
# Checked first, so a negative word wins: "unchecked.svg", "no-check.png".
NO_IMAGE = re.compile(r"(^|[^a-z])no([^a-z]|$)|none|cross|uncheck", re.IGNORECASE)

type CellReader = Callable[[], tuple[list[str], str]]


@dataclass(frozen=True)
class RowReading:
    """The markers of a row under the wanted columns, or why they can't be read."""

    markers: tuple[str, ...] = ()
    """``yes``, ``no`` or ``other`` per column, in the order of ``columns``."""
    problem: str = ""
    """Empty when the row was read; otherwise a short structural reason."""


def read_row(markdown: str, label: str, columns: list[str]) -> RowReading:
    """Find the first row with ``label`` and classify its cells under ``columns``."""
    lines = markdown.splitlines()
    found = [
        hit
        for hit in (
            _row_in_table(lines, label, columns),
            _row_on_lines(lines, label, len(columns)),
        )
        if hit
    ]
    if not found:
        return RowReading(problem="row not found")
    _, read_cells = min(found, key=lambda hit: hit[0])
    cells, problem = read_cells()
    if problem:
        return RowReading(problem=problem)
    return RowReading(markers=tuple(marker(cell) for cell in cells))


def marker(cell: str) -> str:
    """Classify a cell as ``yes``, ``no`` or ``other``."""
    images = _image_words(cell)
    text = HTML_IMG.sub("", IMAGE.sub("", cell))
    text = re.sub(r"<[^>]+>", "", text).replace("\\", "")
    text = visible(text).lower()
    image_values = {
        NO if NO_IMAGE.search(w) else YES if YES_IMAGE.search(w) else OTHER
        for w in images
    }
    if text in YES_WORDS and not images:
        return YES
    if not text and image_values == {YES}:
        return YES
    if (not text or text in NO_WORDS) and image_values <= {NO}:
        return NO
    return OTHER


def _image_words(fragment: str) -> list[str]:
    """Alt text and file name of every Markdown or HTML image in ``fragment``."""
    words = [f"{alt} {src.rsplit('/', 1)[-1]}" for alt, src in images(fragment)]
    for tag in HTML_IMG.findall(fragment):
        attributes = {name.lower(): a or b for name, a, b in HTML_ATTR.findall(tag)}
        words.append(
            f"{attributes.get('alt', '')} {attributes.get('src', '').rsplit('/', 1)[-1]}"
        )
    return words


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
    names = [visible(cell) for cell in header]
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
    texts = (visible(HTML_IMG.sub("", IMAGE.sub("", cell))) for cell in cells)
    return next((text for text in texts if text), "")


def _row_in_table(
    lines: list[str], label: str, columns: list[str]
) -> tuple[int, CellReader] | None:
    """Find the first table row with the label; return its line and a cell reader."""
    for _, header, body in _tables(lines):
        for position, line_index in enumerate(body):
            cells = _split_row(lines[line_index])
            if label in _label_cell(cells):
                above = [_split_row(lines[i]) for i in body[:position]]
                headers = [*reversed(above), header]
                return line_index, lambda h=headers, c=cells: _cells_by_headers(
                    h, c, columns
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
    lines: list[str], label: str, count: int
) -> tuple[int, CellReader] | None:
    """Find the first non-table line starting with the label (div grids, card layouts)."""
    for index, line in enumerate(lines):
        text = visible(re.sub(r"^\s*([#>*+-]+|\d+\.)\s+", "", line))
        if "|" not in line and text.startswith(label):
            return index, lambda i=index: _markers_after(lines, i, label, count)
    return None


def _markers_after(
    lines: list[str], index: int, label: str, count: int
) -> tuple[list[str], str]:
    """Read ``count`` marker cells after the label: on its line, then on the next lines.

    Without a header, cells are read in the order of ``columns``, which is the
    page's column order.
    """
    cells = _cells_after_label(lines[index], label)
    for line in lines[index + 1 :]:
        if len(cells) >= count:
            break
        cell = LIST_BULLET.sub("", line)
        if not cell.strip():
            continue
        if marker(cell) == OTHER:
            break
        cells.append(cell)
    cells += [""] * (count - len(cells))
    return cells[:count], ""


def _cells_after_label(line: str, label: str) -> list[str]:
    """The cells after the label on its line: separated by 2+ spaces or a tab.

    The line is split before ``visible`` collapses its whitespace.
    """
    segments = [visible(segment) for segment in re.split(r"\s{2,}|\t", line)]
    joined = "\t".join(segment for segment in segments if segment)
    rest = joined[joined.find(label) + len(label) :] if label in joined else ""
    return [cell.strip() for cell in rest.split("\t") if cell.strip()]
