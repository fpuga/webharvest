"""Plain data shared by the benchmark: what a subject reads and what it returns."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable


METADATA_FIELDS = ("author", "date_published", "date_modified")
"""The fields of the ``metadata`` key in ``corpus/README.md``, in report order."""


@dataclass(frozen=True)
class Page:
    """One input to a subject."""

    case_id: str
    url: str
    """The final URL of the capture: the base for relative links."""
    html: str


@dataclass(frozen=True)
class Extraction:
    """What a subject produced for one page.

    ``None`` in ``metadata``, ``diagnostics``, ``pages`` or ``url_diagnostics``
    means the subject cannot produce that output at all, so assertions on it are
    scored ``n/a`` instead of ``fail``.
    """

    markdown: str
    """The body only, without frontmatter."""
    metadata: dict[str, str] | None = None
    """``author``, ``date_published`` and ``date_modified`` (``METADATA_FIELDS``).

    A key holds what the subject reported, ``""`` when it found nothing; a key
    is absent when the subject cannot produce that field, which scores ``n/a``.
    """
    diagnostics: tuple[str, ...] | None = None
    """The diagnostic codes of webharvest's whole flow, scored by the ``diagnostic*`` keys."""
    pipeline_diagnostics: tuple[str, ...] | None = None
    """What webharvest's pipeline reported, as ``code: detail``: recorded, never scored.

    The ``diagnostic*`` keys score webharvest's whole flow, gate included, which
    only ``webharvest`` as a subject runs (ticket 33). ``None`` for a subject
    that is not webharvest's pipeline.
    """
    pages: tuple[str, ...] | None = None
    """URLs of the HTML pages a crawl harvested."""
    url_diagnostics: dict[str, tuple[str, ...]] | None = None
    """Diagnostics reported per URL during a crawl."""


class Status(StrEnum):
    """How one config ran on one case."""

    OK = "ok"
    ERROR = "error"
    """The extractor crashed, timed out or printed something unreadable: scored as empty."""
    SKIPPED = "skipped"
    """Nothing to extract from (no response body, or a conditional case that did not recur)."""


class ExtractorError(Exception):
    """A subject's tool crashed, timed out or printed something unreadable."""


class Subject(Protocol):
    """What the benchmark measures: an HTML-to-Markdown extractor, or webharvest's pipeline."""

    @property
    def name(self) -> str: ...

    @property
    def family(self) -> str:
        """``main-content``, ``full-page``, ``boundary+converter``, ``derived`` or ``ceiling``."""
        ...

    @property
    def command(self) -> str:
        """How the tool is called, for the results document."""
        ...

    def version(self) -> str: ...

    def extract(self, page: Page) -> Extraction: ...


@runtime_checkable
class TakesPrepass(Protocol):
    """A subject that places webharvest's pre-pass inside itself.

    Any other subject reads the pre-passed HTML (``with_prepass``).
    """

    def with_prepass(self) -> Subject: ...
