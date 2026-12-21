"""webharvest's whole flow as a bench subject: ``harvest`` over the snapshots.

``WebharvestSubject`` runs ``webharvest.harvest.harvest`` on a case's URL as
``webharvest page`` does, or as ``webharvest crawl`` for a ``discovery`` case,
with ``SnapshotFetcher`` and ``SnapshotRenderer`` as its network, and scores
what the agent reads: ``manifest.json`` and the page's Markdown file. How the
snapshots answer what they did not capture is in ``bench/README.md``.
"""

import json
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from bench.corpus import SNAPSHOTS, Case
from bench.extractors._frontmatter import FRONTMATTER
from bench.extractors.pipeline import stages
from bench.model import METADATA_FIELDS, Extraction
from bench.replay import SnapshotFetcher, SnapshotRenderer
from webharvest import __version__
from webharvest.crawl import Crawl
from webharvest.extract import DEFAULT_EXTRACTOR
from webharvest.harvest import HarvestRequest, harvest
from webharvest.manifest import Outcome
from webharvest.output import manifest_path
from webharvest.polite import Clock
from webharvest.render import RenderMode


class InstantClock:
    """A clock whose ``sleep`` only moves ``monotonic`` on: politeness without waiting.

    The snapshots are local files, so nobody's server needs the harvest's
    spacing, and a crawl of 200 pages would otherwise take minutes.
    """

    def __init__(self) -> None:
        self._now = 0.0

    def sleep(self, seconds: float) -> None:
        self._now += seconds

    def monotonic(self) -> float:
        return self._now

    @property
    def clock(self) -> Clock:
        return Clock(self.sleep, self.monotonic)


class WebharvestSubject:
    """``harvest`` with ``--render auto``, no image download and no Wayback.

    A ``discovery`` case is crawled from its URL with the case's ``max_pages``;
    any other case is harvested as one page. Each case gets its own temporary
    output directory, so the cases can run in parallel.
    """

    name = "webharvest"
    family = "harvest"

    def __init__(self, cases: Iterable[Case], root: Path = SNAPSHOTS) -> None:
        cases = tuple(cases)
        self._fetcher = SnapshotFetcher(cases, root)
        self._renderer = SnapshotRenderer(cases, root)

    @property
    def command(self) -> str:
        flow = "harvest(render=auto, download_images=False, wayback=False)"
        return f"webharvest {flow} on SnapshotFetcher, SnapshotRenderer: {stages(DEFAULT_EXTRACTOR, metadata=True)}"

    def version(self) -> str:
        return f"{__version__} ({DEFAULT_EXTRACTOR.converter.label})"

    def harvest(self, case: Case) -> Extraction:
        with TemporaryDirectory(prefix="bench-webharvest-") as directory:
            out_dir = Path(directory)
            request = HarvestRequest(
                urls=(case.url,),
                out_dir=out_dir,
                render=RenderMode.AUTO,
                crawl=_crawl(case),
            )
            harvest(
                request,
                fetcher=self._fetcher,
                renderer=self._renderer,
                clock=InstantClock().clock,
            )
            return read_output(out_dir, crawl=request.crawl is not None)


def _crawl(case: Case) -> Crawl | None:
    if case.kind != "discovery":
        return None
    return Crawl() if case.max_pages is None else Crawl(max_pages=case.max_pages)


def read_output(out_dir: Path, *, crawl: bool) -> Extraction:
    """What an agent reads in ``out_dir``: the manifest, and the first page's file.

    The first record is the requested URL's, the seed's in a crawl. Its
    Markdown body, with its line endings as written, and its frontmatter's
    metadata are scored; ``metadata`` is ``None`` when the page has no file. A
    crawl adds every record's URLs.
    """
    records = json.loads(manifest_path(out_dir).read_text(encoding="utf-8"))["pages"]
    first = records[0]
    markdown, metadata = "", None
    if first["file"]:
        markdown, frontmatter = _split(
            (out_dir / first["file"]).read_text(encoding="utf-8", newline="")
        )
        metadata = {field: frontmatter.get(field) or "" for field in METADATA_FIELDS}
    extraction = Extraction(
        markdown=markdown, metadata=metadata, diagnostics=_codes(first)
    )
    if not crawl:
        return extraction
    pages = tuple(
        record["final_url"] or record["url"]
        for record in records
        if record["outcome"] == Outcome.HARVESTED
    )
    recorded: dict[str, tuple[str, ...]] = {}
    for record in records:
        for url in (record["url"], record["final_url"]):
            if url:
                recorded.setdefault(url, _codes(record))
    return replace(extraction, pages=pages, url_diagnostics=recorded)


def _codes(record: dict) -> tuple[str, ...]:
    return tuple(diagnostic["code"] for diagnostic in record["diagnostics"])


def _split(text: str) -> tuple[str, dict]:
    """The body and the frontmatter's fields of a page's Markdown file.

    webharvest writes its frontmatter as YAML (``webharvest.frontmatter``), so
    it is read as YAML, not line by line as ``split_frontmatter`` reads the
    third-party tools' frontmatter, which is not always valid YAML.
    """
    match = FRONTMATTER.match(text)
    if match is None:
        return text, {}
    fields = yaml.safe_load(match.group(1)) or {}
    return text[match.end() :].removeprefix("\n"), fields
