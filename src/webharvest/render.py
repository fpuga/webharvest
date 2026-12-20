"""The ``Renderer`` port: a page loaded in a headless browser, its DOM once its scripts ran.

A render is its own port, neither a ``Fetcher`` nor a pipeline stage (ADR 0001):
it may be absent, it costs more, and it produces the pipeline's input. Its
adapter over the local Chrome is ``chrome.ChromeRenderer``.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from webharvest.diagnostics import Diagnostic
from webharvest.fetch import Response


class RenderMode(StrEnum):
    """When a harvest renders an HTML page: ``--render``."""

    AUTO = "auto"
    """When an escalation signal fires on its static HTML."""
    ALWAYS = "always"
    NEVER = "never"

    @property
    def uses_browser(self) -> bool:
        """Whether a harvest in this mode may render a page, and so looks for Chrome."""
        return self is not RenderMode.NEVER

    @property
    def required(self) -> bool:
        """Whether every HTML page must be rendered: the harvest cannot do without Chrome."""
        return self is RenderMode.ALWAYS


@dataclass(frozen=True)
class Rendered:
    """What a render obtained: the page's DOM after its scripts ran."""

    final_url: str
    """The URL the page ended at, after redirects."""
    http_status: int
    """The status of the page's main document."""
    headers: Mapping[str, str]
    """The main document's response headers, names in lower case, for the gate."""
    html: str
    """The DOM, serialised."""
    waited_for: str
    """What ended the wait for the page to settle, for the ``rendered`` diagnostic."""

    def as_response(self, url: str) -> Response:
        """The render as the response to ``url``, the DOM its body: what the gate reads."""
        return Response(
            url=url,
            final_url=self.final_url,
            status=self.http_status,
            headers=self.headers,
            body=self.html.encode(),
        )


class RenderError(Exception):
    """The render obtained no page; ``diagnostic`` says why."""

    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(f"{diagnostic.code}: {diagnostic.detail}")
        self.diagnostic = diagnostic


class Renderer(Protocol):
    def render(self, url: str) -> Rendered:
        """Load ``url`` in a browser and take its DOM; raise ``RenderError`` without one."""
        ...
