"""Rough DOM pre-pass prototype, run before an extractor (``+pp`` configs).

It targets the patterns no extractor fixes on its own (research 02, "Combination
patterns" #1, plus unhiding ``[hidden]`` panels from ticket 09): markers that
have no text, lazy images, collapsed or JS-hidden content, permalink anchors,
and NBSP. A prototype to measure the idea: the real pre-pass is built in the
implementation slices. lxml re-serialises the page, which may itself change
what an extractor sees.
"""

import re
from urllib.parse import urljoin

from lxml import html as lxml_html


YES = "✓"
NO = "✗"
# research 02: /(^|-)(tick|check|checked|yes|cross|no)(-|$)/, plus minus/unchecked.
YES_CLASS = re.compile(r"(^|-)(tick|check|checked|yes)(-|$)")
NO_CLASS = re.compile(r"(^|-)(cross|no|minus|unchecked|times)(-|$)")
LAZY_SRC = ("data-src", "data-lazy-src", "data-original")
PERMALINK_TEXT = {"", "¶", "#", "§", "🔗", "link"}
VISIBILITY_HIDDEN = re.compile(r"visibility\s*:\s*hidden\s*;?\s*", re.IGNORECASE)
UTF8_PARSER = lxml_html.HTMLParser(encoding="utf-8")


def prepass(html: str, page_url: str) -> str:
    tree = lxml_html.document_fromstring(html.encode(), parser=UTF8_PARSER)
    for step in (
        _icons_to_text,
        _class_markers,
        _lazy_images,
        _unhide,
        _unwrap_details,
    ):
        step(tree)
    _links(tree, page_url)
    _normalise_nbsp(tree)
    doctype = tree.getroottree().docinfo.doctype or None
    return lxml_html.tostring(tree, encoding="unicode", doctype=doctype)


def _replace_with_text(element: lxml_html.HtmlElement, text: str) -> None:
    """Replace ``element`` (and its children) by ``text``, keeping its tail."""
    parent = element.getparent()
    if parent is None:
        return
    joined = text + (element.tail or "")
    previous = element.getprevious()
    if previous is not None:
        previous.tail = (previous.tail or "") + joined
    else:
        parent.text = (parent.text or "") + joined
    parent.remove(element)


def _icons_to_text(tree: lxml_html.HtmlElement) -> None:
    """``svg[aria-label|title]`` and ``[role=img][aria-label]`` become their label."""
    for element in tree.xpath("//svg | //*[@role='img'][@aria-label]"):
        title = element.find("title")
        label = element.get("aria-label") or (
            title.text_content() if title is not None else ""
        )
        if label.strip():
            _replace_with_text(element, label.strip())


def _is_empty(element: lxml_html.HtmlElement) -> bool:
    return len(element) == 0 and not (element.text or "").strip()


def _class_markers(tree: lxml_html.HtmlElement) -> None:
    """An empty element whose class reads tick/check or cross/minus gets ✓ or ✗."""
    for element in tree.xpath(
        "//td[@class] | //th[@class] | //span[@class] | //i[@class]"
    ):
        if not _is_empty(element):
            continue
        classes = element.get("class", "").split()
        if any(YES_CLASS.search(name) for name in classes):
            element.text = YES
        elif any(NO_CLASS.search(name) for name in classes):
            element.text = NO


def _lazy_images(tree: lxml_html.HtmlElement) -> None:
    for image in tree.iter("img"):
        if image.get("src"):
            continue
        lazy = next((image.get(name) for name in LAZY_SRC if image.get(name)), None)
        if lazy:
            image.set("src", lazy)


def _unhide(tree: lxml_html.HtmlElement) -> None:
    """Show ``[hidden]`` panels and text that waits for JS behind ``visibility: hidden``."""
    for element in tree.xpath("//*[@hidden]"):
        del element.attrib["hidden"]
    for element in tree.xpath("//*[@style]"):
        style = element.get("style", "")
        if VISIBILITY_HIDDEN.search(style) and element.text_content().strip():
            element.set("style", VISIBILITY_HIDDEN.sub("", style).strip())


def _unwrap_details(tree: lxml_html.HtmlElement) -> None:
    for summary in tree.xpath("//details/summary"):
        summary.tag = "p"
    for details in tree.iter("details"):
        details.tag = "div"


def _is_permalink(anchor: lxml_html.HtmlElement) -> bool:
    href = anchor.get("href", "")
    if "headerlink" in anchor.get("class", "").split():
        return True
    if not href.startswith("#") or anchor.text_content().strip() not in PERMALINK_TEXT:
        return False
    in_heading = anchor.xpath(
        "ancestor::h1 | ancestor::h2 | ancestor::h3 | ancestor::h4 | ancestor::h5 | ancestor::h6"
    )
    in_permalink = anchor.xpath(
        "ancestor::*[contains(concat(' ', @class, ' '), ' permalink ')]"
    )
    return bool(in_heading or in_permalink)


def _links(tree: lxml_html.HtmlElement, page_url: str) -> None:
    """Drop permalink anchors; make in-page links absolute on the page URL.

    Some extractors resolve ``#x`` against the site root (a ``<base>`` or the
    host), which turns an in-page link into a wrong one.
    """
    for anchor in tree.xpath("//a[@href]"):
        if _is_permalink(anchor):
            _replace_with_text(anchor, "")
        elif anchor.get("href", "").startswith("#"):
            anchor.set("href", urljoin(page_url, anchor.get("href")))


def _normalise_nbsp(tree: lxml_html.HtmlElement) -> None:
    for element in tree.iter():
        if isinstance(element.tag, str):
            if element.text:
                element.text = element.text.replace("\xa0", " ")
            if element.tail:
                element.tail = element.tail.replace("\xa0", " ")
