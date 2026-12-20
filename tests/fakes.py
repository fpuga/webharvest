"""In-memory fakes for the ports of webharvest (ADR 0001), its clock and the bench's ``Subject``.

Each fake returns what the test programmed and records its ``calls``. The fakes
are exposed as fixtures in ``tests/conftest.py``.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urljoin

import pytest

from bench.model import Extraction, Page
from tests.helpers import html_response
from webharvest.convert import ConversionError
from webharvest.diagnostics import Code, Diagnostic
from webharvest.fetch import FetchError, Response
from webharvest.images import ImageDownloadError
from webharvest.polite import Clock
from webharvest.render import Rendered, RenderError


SITE_FILES = ("/robots.txt", "/sitemap.xml")
"""What a crawl asks every site for, besides its pages."""
NOT_FOUND = "<html><body><h1>Not Found</h1></body></html>"


@dataclass
class FakeClock:
    """``sleep`` and ``monotonic`` without waiting: ``sleep`` advances ``monotonic``."""

    now: float = 0.0
    sleeps: list[float] = field(default_factory=list)

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def advance(self, seconds: float) -> None:
        """Let ``seconds`` pass without a ``sleep``, as a slow response would."""
        self.now += seconds

    @property
    def clock(self) -> Clock:
        """This fake as the ``Clock`` the package waits on."""
        return Clock(self.sleep, self.monotonic)


@dataclass
class FakeConverter:
    """A ``Converter`` that returns ``markdown`` and records the HTML it was given."""

    markdown: str = "converted"
    label: str = "fake 1.0"
    calls: list[str] = field(default_factory=list)
    error: ConversionError | None = None

    def fail(self, message: str) -> None:
        """Raise ``ConversionError(message)`` on every conversion from now on."""
        self.error = ConversionError(message)

    def convert(self, html: str) -> str:
        self.calls.append(html)
        if self.error is not None:
            raise self.error
        return self.markdown


@dataclass
class FakeFetcher:
    """A ``Fetcher`` that answers only the URLs a test programmed."""

    answers: dict[str, Response | FetchError | KeyboardInterrupt] = field(
        default_factory=dict
    )
    calls: list[str] = field(default_factory=list)
    in_turn: dict[str, list[Response | FetchError]] = field(default_factory=dict)

    def respond(self, response: Response) -> None:
        """Answer ``response.url`` with ``response``."""
        self.answers[response.url] = response

    def respond_in_turn(self, url: str, *answers: Response | FetchError) -> None:
        """Answer ``url`` with each of ``answers`` in turn; the last one repeats."""
        self.in_turn[url] = list(answers)

    def fail(self, url: str, code: Code, detail: str = "fake failure") -> None:
        """Answer ``url`` with a ``FetchError``: no response at all."""
        self.answers[url] = FetchError(Diagnostic(code, detail))

    def interrupt(self, url: str) -> None:
        """Raise ``KeyboardInterrupt`` when ``url`` is fetched, as Ctrl+C would."""
        self.answers[url] = KeyboardInterrupt()

    def site(self, root: str, pages: Mapping[str, str | Response]) -> None:
        """Answer the pages of a site, each at ``urljoin(root, path)``.

        A ``str`` is served as an HTML page. ``/robots.txt`` and ``/sitemap.xml``,
        at the root of the host whatever the path of ``root``, answer 404 unless
        ``pages`` has them: give them with their leading ``/``.
        """
        for path in SITE_FILES:
            self.respond(html_response(urljoin(root, path), NOT_FOUND, status=404))
        for path, page in pages.items():
            url = urljoin(root, path)
            self.respond(
                page if isinstance(page, Response) else html_response(url, page)
            )

    def fetch(self, url: str) -> Response:
        self.calls.append(url)
        if turns := self.in_turn.get(url):
            answer = turns.pop(0) if len(turns) > 1 else turns[0]
            if isinstance(answer, FetchError):
                raise answer
            return answer
        if url not in self.answers:
            # Not an exception the code under test could catch: the test fails.
            pytest.fail(f"FakeFetcher: no answer programmed for {url}")
        answer = self.answers[url]
        if isinstance(answer, FetchError | KeyboardInterrupt):
            raise answer
        return answer


@dataclass
class FakeImageSink:
    """An ``ImageSink`` that answers only the ``src`` values a test programmed."""

    answers: dict[str, str | ImageDownloadError] = field(default_factory=dict)
    calls: list[tuple[str, int]] = field(default_factory=list)

    def localise_as(self, src: str, local: str) -> None:
        """Answer ``src`` with ``local``; ``src`` itself keeps the image as it is."""
        self.answers[src] = local

    def fail(self, src: str, reason: str) -> None:
        """Raise ``ImageDownloadError(reason)`` when ``src`` is localised."""
        self.answers[src] = ImageDownloadError(reason)

    def localise(self, src: str, index: int) -> str:
        self.calls.append((src, index))
        if src not in self.answers:
            # Not an exception the code under test could catch: the test fails.
            pytest.fail(f"FakeImageSink: no answer programmed for {src!r}")
        answer = self.answers[src]
        if isinstance(answer, ImageDownloadError):
            raise answer
        return answer


@dataclass
class FakeRenderer:
    """A ``Renderer`` that renders only the URLs a test programmed."""

    answers: dict[str, Rendered | RenderError] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    def renders(  # noqa: PLR0913 - every field of a Rendered, with defaults
        self,
        url: str,
        html: str,
        *,
        final_url: str | None = None,
        status: int = 200,
        headers: Mapping[str, str] | None = None,
        waited_for: str = "network idle",
    ) -> None:
        """Render ``url`` as ``html``; the final URL is ``url`` unless given."""
        self.answers[url] = Rendered(
            final_url=final_url or url,
            http_status=status,
            headers=headers or {"content-type": "text/html; charset=utf-8"},
            html=html,
            waited_for=waited_for,
        )

    def fail(self, url: str, code: Code, detail: str = "fake failure") -> None:
        """Answer ``url`` with a ``RenderError``: no page at all."""
        self.answers[url] = RenderError(Diagnostic(code, detail))

    def render(self, url: str) -> Rendered:
        self.calls.append(url)
        if url not in self.answers:
            # Not an exception the code under test could catch: the test fails.
            pytest.fail(f"FakeRenderer: no answer programmed for {url}")
        answer = self.answers[url]
        if isinstance(answer, RenderError):
            raise answer
        return answer


@dataclass
class EchoSubject:
    """A bench ``Subject`` that returns the HTML it was given as the Markdown body."""

    name: str = "echo"
    family: str = "full-page"
    command: str = "echo"
    calls: list[Page] = field(default_factory=list)

    def version(self) -> str:
        return "1"

    def extract(self, page: Page) -> Extraction:
        self.calls.append(page)
        return Extraction(markdown=page.html)
