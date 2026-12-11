"""Rust converters: a selector scope converted by htmd (``bench/install.sh`` builds it)."""

from dataclasses import dataclass
from pathlib import Path

from lxml import html as lxml_html

from bench.extractors._subprocess import run_tool
from bench.model import Extraction, Page


TOOLS_DIR = Path(__file__).resolve().parents[2] / ".cache" / "bench-tools"
HTMD = TOOLS_DIR / "bin" / "htmd"
UTF8_PARSER = lxml_html.HTMLParser(encoding="utf-8")
SCOPE = "//main | //article | //*[@role='main']"
"""``main, article, [role=main]``, else ``body``: a boundary with no heuristics."""


def scope(html: str) -> str:
    """The outermost elements matching ``SCOPE``, in document order, or the body."""
    # Bytes plus an explicit encoding: lxml refuses str input with an XML declaration.
    try:
        tree = lxml_html.document_fromstring(html.encode(), parser=UTF8_PARSER)
    except (
        lxml_html.etree.ParserError
    ):  # no element at all, e.g. an empty challenge body
        return ""
    matches = tree.xpath(SCOPE)
    matched = set(matches)
    outermost = [
        element
        for element in matches
        if not any(a in matched for a in element.iterancestors())
    ]
    if not outermost:
        body = tree.find("body")
        outermost = [body if body is not None else tree]
    return "\n".join(
        lxml_html.tostring(element, encoding="unicode") for element in outermost
    )


@dataclass(frozen=True)
class ScopeHtmd:
    name: str = "scope-htmd"
    family: str = "boundary+converter"
    command: str = "scope(main, article, [role=main] | body) → htmd --ignored-tags head,script,style,noscript"

    def version(self) -> str:
        return f"htmd-cli {run_tool([HTMD, '--version'], '').split()[-1]}"

    def extract(self, page: Page) -> Extraction:
        markdown = run_tool(
            [HTMD, "--ignored-tags", "head,script,style,noscript"], scope(page.html)
        )
        return Extraction(markdown=markdown)
