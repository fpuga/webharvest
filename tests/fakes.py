"""In-memory fakes for the Protocol seams of webharvest.

Each fake records its calls and arrives with the slice that adds its seam
(for example a ``FakeFetcher`` for the ``Fetcher`` Protocol).
"""

from dataclasses import dataclass, field


@dataclass
class FakeConverter:
    """A ``Converter`` that returns ``markdown`` and records the HTML it was given."""

    markdown: str = "converted"
    label: str = "fake 1.0"
    calls: list[str] = field(default_factory=list)

    def convert(self, html: str) -> str:
        self.calls.append(html)
        return self.markdown
