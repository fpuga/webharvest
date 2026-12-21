"""Plain data shared by the benchmark: what a subject reads and what it returns."""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol, runtime_checkable


if TYPE_CHECKING:
    from bench.corpus import Case


METADATA_FIELDS = ("title", "author", "date_published", "date_modified")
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
    """``title``, ``author``, ``date_published`` and ``date_modified`` (``METADATA_FIELDS``).

    A key holds what the subject reported, ``""`` when it found nothing; a key
    is absent when the subject cannot produce that field, which scores ``n/a``.
    """
    diagnostics: tuple[str, ...] | None = None
    """The diagnostic codes of webharvest's whole flow, scored by the ``diagnostic*`` keys.

    Those of the case's own URL, the seed's in a crawl.
    """
    pipeline_diagnostics: tuple[str, ...] | None = None
    """What webharvest's pipeline reported, as ``code: detail``: recorded, never scored.

    The ``diagnostic*`` keys score webharvest's whole flow, gate included, which
    only ``webharvest`` as a subject runs (ticket 33). ``None`` for a subject
    that is not webharvest's pipeline.
    """
    pages: tuple[str, ...] | None = None
    """The final URL of each page a crawl harvested."""
    url_diagnostics: dict[str, tuple[str, ...]] | None = None
    """Every URL a crawl recorded, as discovered and as final, with its diagnostic codes."""


class Status(StrEnum):
    """How one config ran on one case."""

    OK = "ok"
    ERROR = "error"
    """The extractor crashed, timed out or printed something unreadable: scored as empty."""
    SKIPPED = "skipped"
    """Nothing to extract from.

    No response body, a conditional case that did not recur, or a text page for
    a subject that extracts HTML (``TextPageError``).
    """


class ExtractorError(Exception):
    """A subject's tool crashed, timed out or printed something unreadable."""


class Measured(Protocol):
    """What the results say about anything the benchmark measures."""

    @property
    def name(self) -> str: ...

    @property
    def family(self) -> str:
        """``main-content``, ``full-page``, ``boundary+converter``, ``derived``, ``harvest`` or ``ceiling``."""
        ...

    @property
    def command(self) -> str:
        """How the tool is called, for the results document."""
        ...

    def version(self) -> str: ...


class Subject(Measured, Protocol):
    """An HTML-to-Markdown extractor, or webharvest's pipeline: it extracts one input."""

    def extract(self, page: Page) -> Extraction: ...


@runtime_checkable
class HarvestSubject(Measured, Protocol):
    """webharvest's whole flow: it harvests a case's URL itself, from the snapshots.

    Fetch, gate, render, extraction and, for a ``discovery`` case, the crawl, so
    the ``diagnostic*`` and ``discovery`` keys are scored. Its configs read the
    ``replay`` input.
    """

    def harvest(self, case: Case) -> Extraction: ...


@runtime_checkable
class TakesPrepass(Protocol):
    """A subject that places webharvest's pre-pass inside itself.

    Any other subject reads the pre-passed HTML (``with_prepass``).
    """

    def with_prepass(self) -> Subject: ...
