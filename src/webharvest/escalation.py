"""Escalation: whether an HTML page is rendered, and the page its render gives, gated.

``--render`` decides, and under ``auto`` the escalation signals: facts in the
static DOM that suggest the page needs a render (``CONTEXT.md``). Their list is
closed and generic: a render that was not needed costs time, a missed one
costs content, so they may fire generously. Each signal's ``evidence`` goes
into the ``rendered`` diagnostic. A render goes through the gate like a static
response.
"""

from dataclasses import dataclass
from enum import StrEnum

from lxml import html as lxml_html

from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import Dom, noscript_text, parse, visible_text
from webharvest.fetch import Response
from webharvest.gate import gate
from webharvest.main_content import MainContent
from webharvest.render import Renderer, RenderError, RenderMode


LOADING_INDICATORS = (
    "descendant-or-self::*[@aria-busy='true'"
    " or (@role='progressbar' and not(@aria-valuenow))"
    " or @role='status']"
)
"""What a page shows while it loads content, before the status's text is checked.

``aria-busy="true"``; a progress bar without ``aria-valuenow``, which WAI-ARIA 1.2
(``#progressbar``) omits when the value is indeterminate; a status, kept only
when it has text. A progress bar with a value (reading progress) and an empty
status (a live region waiting for announcements) do not load anything: both
fired on Postgres.ai's blog.
"""
LOADING_ATTRIBUTES = ("role", "aria-busy")
"""The attributes an indicator's evidence quotes."""
SPA_ROOT_IDS = ("app", "root", "__next", "__nuxt")
"""The ids single-page application frameworks mount the page into."""
MIN_MAIN_CONTENT_CHARS = 200
"""Below this many characters of visible text, the main content is a shell.

On the corpus' static pages with any text, the shortest main content has 644
characters (a Devart docs page that passes statically); the pages under it
have none (challenges, a frameset, a thread served inside ``<noscript>``).
"""
MIN_NOSCRIPT_CHARS = 1000
"""From this many characters of ``<noscript>`` text, the main content is not a shell.

The converter keeps ``<noscript>``, where some sites serve the whole page for
readers without JavaScript, and their render may hold less: Discourse writes a
thread's posts as they scroll into view. The limit is higher than the visible
text's because most ``<noscript>`` only ask for JavaScript. On the corpus the
longest of those has 157 characters, and the main content of the Discourse
thread, 4437.
"""


class SignalKind(StrEnum):
    LOADING_INDICATOR = "loading indicator"
    """In the main content: ``aria-busy="true"``, an indeterminate progress bar, a status with text."""
    EMPTY_SPA_ROOT = "empty SPA root"
    """An element with one of ``SPA_ROOT_IDS`` and no visible text, anywhere."""
    NEAR_EMPTY_MAIN_CONTENT = "near-empty main content"
    """Less than ``MIN_MAIN_CONTENT_CHARS`` characters of visible text in the main content.

    Unless its ``<noscript>`` text reaches ``MIN_NOSCRIPT_CHARS``.
    """


@dataclass(frozen=True)
class EscalationSignal:
    kind: SignalKind
    evidence: str
    """What fired, for the agent: the element, the root's id, the length of text."""

    def __str__(self) -> str:
        return f"{self.kind} {self.evidence}"


def escalation_signals(
    dom: Dom, main_content: MainContent
) -> tuple[EscalationSignal, ...]:
    """The signals that fire on ``dom``, untouched by the pre-pass, in their kind's order.

    ``main_content`` selects the region the first and third signals look at.
    """
    selection = main_content.select(dom)
    found = (
        _loading_indicator(selection.elements),
        _empty_spa_root(dom),
        _near_empty(selection.elements),
    )
    return tuple(signal for signal in found if signal)


def render_reason(dom: Dom, mode: RenderMode, main_content: MainContent) -> str | None:
    """Why the page of the static ``dom`` is rendered, or ``None`` when it is not.

    With ``auto``, the signals that fire, ``main_content`` selecting the
    region they look at.
    """
    if mode is RenderMode.NEVER:
        return None
    if mode is RenderMode.ALWAYS:
        return "--render always"
    signals = escalation_signals(dom, main_content)
    return "; ".join(str(signal) for signal in signals) or None


@dataclass(frozen=True)
class RenderedPage:
    """A render the gate let through: the page to extract instead of the static one."""

    response: Response
    """The render as a response: the page's record takes its final URL and status."""
    dom: Dom
    diagnostic: Diagnostic
    """``rendered``: why the page was rendered, and what ended the wait."""


class UnusableRenderError(Exception):
    """The render gave no page to extract; ``diagnostic`` says why.

    ``response`` is the rendered one when the render had one: the gate refused
    it, or its DOM had no content.
    """

    def __init__(
        self, diagnostic: Diagnostic, response: Response | None = None
    ) -> None:
        super().__init__(f"{diagnostic.code}: {diagnostic.detail}")
        self.diagnostic = diagnostic
        self.response = response

    def static_kept(self, reason: str) -> Diagnostic:
        """The diagnostic of a page that keeps its static content instead, rendered for ``reason``.

        ``render_unavailable`` stays itself; any other failure becomes
        ``render_error``, its detail starting with the code it had
        (``dns_error: …``, ``http_error: 404 Not Found``, ``no_content: …``): on
        a harvested page those codes would read as the page's own failure.
        """
        code, detail = self.diagnostic.code, self.diagnostic.detail
        if code is Code.HTTP_ERROR and self.response is not None:
            detail = f"{self.response.status} {detail}"
        if code not in {Code.RENDER_UNAVAILABLE, Code.RENDER_ERROR}:
            code, detail = Code.RENDER_ERROR, f"{code}: {detail}"
        return Diagnostic(code, f"{detail}; {reason}")


def render_page(url: str, renderer: Renderer, reason: str) -> RenderedPage:
    """``url`` rendered by ``renderer``, rendered for ``reason``, and gated.

    Raises ``UnusableRenderError`` with the ``RenderError``'s diagnostic, or the
    gate's on the rendered response.
    """
    try:
        rendered = renderer.render(url)
    except RenderError as error:
        raise UnusableRenderError(error.diagnostic) from error
    response = rendered.as_response(url)
    if blocked := gate(response):
        [diagnostic] = blocked
        raise UnusableRenderError(diagnostic, response)
    return RenderedPage(
        response,
        parse(rendered.html, rendered.final_url),
        Diagnostic(Code.RENDERED, f"{reason}; waited for {rendered.waited_for}"),
    )


def _loading_indicator(
    elements: tuple[lxml_html.HtmlElement, ...],
) -> EscalationSignal | None:
    indicators = [
        indicator
        for element in elements
        for indicator in element.xpath(LOADING_INDICATORS)
        if indicator.get("aria-busy") == "true"
        or indicator.get("role") != "status"
        or visible_text(indicator)
    ]
    if not indicators:
        return None
    others = f" and {len(indicators) - 1} more" if len(indicators) > 1 else ""
    return EscalationSignal(
        SignalKind.LOADING_INDICATOR, f"{_start_tag(indicators[0])}{others}"
    )


def _empty_spa_root(dom: Dom) -> EscalationSignal | None:
    for root_id in SPA_ROOT_IDS:
        for element in dom.root.xpath("//*[@id=$id]", id=root_id):
            if not visible_text(element):
                return EscalationSignal(SignalKind.EMPTY_SPA_ROOT, f"#{root_id}")
    return None


def _near_empty(elements: tuple[lxml_html.HtmlElement, ...]) -> EscalationSignal | None:
    length = sum(len(visible_text(element)) for element in elements)
    if length >= MIN_MAIN_CONTENT_CHARS:
        return None
    if sum(len(noscript_text(element)) for element in elements) >= MIN_NOSCRIPT_CHARS:
        return None
    return EscalationSignal(
        SignalKind.NEAR_EMPTY_MAIN_CONTENT, f"{length} characters of text"
    )


def _start_tag(element: lxml_html.HtmlElement) -> str:
    """The element's start tag with only the attributes that made it an indicator."""
    attributes = "".join(
        f' {name}="{element.get(name)}"'
        for name in LOADING_ATTRIBUTES
        if element.get(name) is not None
    )
    return f"<{element.tag}{attributes}>"
