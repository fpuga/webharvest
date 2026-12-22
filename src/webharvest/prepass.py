"""The DOM pre-pass: what no converter fixes on its own, done on the whole page.

Ported from the bench prototype that measured it on the corpus: text-less
markers become text, lazy images get their ``src``, collapsed or JS-hidden
content is shown, permalink anchors and the links of titles to themselves go,
every URL becomes absolute and NBSP becomes a space. Each step is a ``DomStep``
that changes the tree in place, and ``PREPASS_STEPS`` runs them in an order some
of them rely on (see its docstring).
"""

import re
from collections.abc import Callable
from urllib.parse import unquote

from lxml import html as lxml_html

from webharvest.dom import Dom
from webharvest.url import resolve


DomStep = Callable[[Dom], None]
"""A pre-pass step: changes the tree in place."""
YES = "✓"
NO = "✗"
# research 02's tick/check/cross words, plus minus/unchecked/times/xmark.
YES_WORDS = frozenset({"tick", "check", "checked", "yes"})
NO_WORDS = frozenset({"cross", "no", "minus", "unchecked", "times", "xmark"})
ICON_CLASS = re.compile(r"^(?:icon|fa|glyphicon|bi)[-_]+(.+)$")
"""An icon-font class: ``icon--tick``, ``icon-check``, ``fa-check-circle``."""
LAZY_SRC = ("data-src", "data-lazy-src", "data-original")
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
PERMALINK_SYMBOLS = frozenset({"¶", "#", "§", "🔗"})
PERMALINK_TEXT = PERMALINK_SYMBOLS | {"", "link"}
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))
"""Characters nobody sees and ``str.strip`` keeps, as ``str.translate`` deletes them."""
VISIBILITY_HIDDEN = re.compile(r"visibility\s*:\s*hidden\s*;?\s*", re.IGNORECASE)
URL_ATTRIBUTES = ("href", "src")


def icons_to_text(dom: Dom) -> None:
    """``svg[aria-label|title]`` and an empty ``[role=img][aria-label]`` become their label.

    A ``[role=img]`` holding an image or text (a ``<figure>`` around an
    ``<img>``) is left alone: replacing it would drop what it holds.
    """
    for element in dom.root.xpath(
        "//svg | //*[@role='img'][@aria-label][not(.//img)][not(normalize-space())]"
    ):
        title = element.find("title")
        label = element.get("aria-label") or (
            title.text_content() if title is not None else ""
        )
        if label.strip():
            _replace_with_text(element, label.strip())


def class_markers(dom: Dom) -> None:
    """An empty cell or icon whose class reads tick/check or cross/minus gets ✓ or ✗.

    Icons inside a ``<button>`` are controls (a quantity "minus"), not markers.
    A negative word wins, as in the scorer's image names.
    """
    for element in dom.root.xpath(
        "//td[@class] | //th[@class] | //span[@class] | //i[@class]"
    ):
        if not _is_empty(element) or element.xpath("ancestor::button"):
            continue
        words = _class_words(element)
        if words & NO_WORDS:
            element.text = NO
        elif words & YES_WORDS:
            element.text = YES


def lazy_images(dom: Dom) -> None:
    """A lazy-loaded image gets its real ``src``, over none or a ``data:`` placeholder."""
    for image in dom.root.iter("img"):
        src = image.get("src", "").strip()
        if src and not src.startswith("data:"):
            continue
        lazy = next((image.get(name) for name in LAZY_SRC if image.get(name)), None)
        if lazy:
            image.set("src", lazy)


def unhide(dom: Dom) -> None:
    """Show ``[hidden]`` panels and text that waits for JS behind ``visibility: hidden``."""
    for element in dom.root.xpath("//*[@hidden]"):
        del element.attrib["hidden"]
    for element in dom.root.xpath("//*[@style]"):
        style = element.get("style", "")
        if VISIBILITY_HIDDEN.search(style) and element.text_content().strip():
            element.set("style", VISIBILITY_HIDDEN.sub("", style).strip())


def unwrap_details(dom: Dom) -> None:
    """``<details>`` becomes a ``<div>`` and its ``<summary>`` a paragraph."""
    for summary in dom.root.xpath("//details/summary"):
        summary.tag = "p"
    for details in dom.root.iter("details"):
        details.tag = "div"


def drop_permalinks(dom: Dom) -> None:
    """Remove the anchors that only link a heading or a cell to itself."""
    for anchor in dom.root.xpath("//a[@href]"):
        if _is_permalink(anchor):
            _replace_with_text(anchor, "")


def unlink_headings(dom: Dom) -> None:
    """A heading whose whole text links to its own section loses the link, not its content.

    A permalink symbol in an element of its own inside the link goes too; one in
    the title's text ("What is new in C#") stays.
    """
    for heading in dom.root.iter(*HEADINGS):
        for link in heading.xpath(".//a[starts-with(@href, '#')]"):
            holds_it_all = _visible_text(link) == _visible_text(heading)
            if holds_it_all and _starts_section(heading, link.get("href")[1:]):
                for element in link.xpath(".//span | .//*[@aria-hidden='true']"):
                    if _visible_text(element) in PERMALINK_SYMBOLS:
                        _replace_with_text(element, "")
                link.drop_tag()


def absolute_urls(dom: Dom) -> None:
    """Resolve every ``href`` and ``src`` against ``dom.base_url``, as a browser does.

    The Markdown travels without its page, and the converter resolves nothing.
    Unlike a browser, an in-page link (``#top``) resolves against the page's
    URL even under a ``<base>``: its author meant this page, not the base (a
    single-page app's ``<base href="/">`` would send it to the home page).
    Empty values, and values that cannot be parsed, are left as they are.
    """
    for attribute in URL_ATTRIBUTES:
        for element in dom.root.xpath(f"//*[@{attribute}]"):
            url = element.get(attribute).strip()
            if not url:
                continue
            try:
                base = dom.url if url.startswith("#") else dom.base_url
                element.set(attribute, resolve(base, url))
            except ValueError:  # an unparsable URL, such as an unclosed IPv6 host
                continue


def normalise_nbsp(dom: Dom) -> None:
    """NBSP in the text becomes a space; attribute values are left as they are."""
    for element in dom.root.iter():
        if isinstance(element.tag, str):
            if element.text:
                element.text = element.text.replace("\xa0", " ")
            if element.tail:
                element.tail = element.tail.replace("\xa0", " ")


PREPASS_STEPS: tuple[DomStep, ...] = (
    icons_to_text,
    class_markers,
    lazy_images,
    unhide,
    unwrap_details,
    drop_permalinks,
    unlink_headings,
    absolute_urls,
    normalise_nbsp,
)
"""The pre-pass of ``DEFAULT_EXTRACTOR``, in order.

Three orders are load-bearing: ``lazy_images`` before ``absolute_urls``, so the
real ``src`` is resolved; ``drop_permalinks`` and ``unlink_headings``, which read
``href="#…"``, before ``absolute_urls``; ``drop_permalinks`` before
``unlink_headings``, so that a permalink beside a title's link does not count as
its text.
"""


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


def _is_empty(element: lxml_html.HtmlElement) -> bool:
    return len(element) == 0 and not (element.text or "").strip()


def _starts_section(heading: lxml_html.HtmlElement, fragment: str) -> bool:
    """Whether ``#fragment`` is ``heading``, a part of it, or a section it is the first heading of."""
    names = {fragment, unquote(fragment)}
    return any(
        element.get("id") in names or element.get("name") in names
        for element in heading.iter("*")
    ) or any(
        section.get("id") in names and next(section.iter(*HEADINGS)) is heading
        for section in heading.iterancestors()
    )


def _visible_text(element: lxml_html.HtmlElement) -> str:
    """The text a reader sees: Docusaurus' permalinks hold only a zero-width space."""
    return element.text_content().translate(ZERO_WIDTH).strip()


def _class_words(element: lxml_html.HtmlElement) -> set[str]:
    """The words of ``element``'s classes that may name a marker.

    A cell's whole class names (``td.checked``); for ``span`` and ``i``, the
    words after an icon-font prefix (``icon--tick``, ``fa-circle-xmark``), so
    utility classes like ``no-print`` or ``check-in`` name nothing.
    """
    classes = element.get("class", "").split()
    if element.tag in {"td", "th"}:
        return set(classes)
    return {
        word
        for name in classes
        if (icon := ICON_CLASS.match(name))
        for word in re.split(r"[-_]+", icon.group(1))
    }


def _is_permalink(anchor: lxml_html.HtmlElement) -> bool:
    href = anchor.get("href", "")
    if "headerlink" in anchor.get("class", "").split():
        return True
    text = _visible_text(anchor)
    if not href.startswith("#") or text not in PERMALINK_TEXT:
        return False
    heading = next(anchor.iterancestors(*HEADINGS), None)
    if heading is not None:
        return text != "link" or _visible_text(heading) != "link"
    in_permalink = anchor.xpath(
        "ancestor::*[contains(concat(' ', @class, ' '), ' permalink ')]"
    )
    return bool(in_permalink)
