"""Run configs over corpus cases and score them.

A config is a subject, with or without the DOM pre-pass, on one input (the
static ``page.html`` or the headless ``rendered.html``), or webharvest's whole
flow on the ``replay`` of every snapshot. Extracted Markdown is
third-party content: it goes to the gitignored ``OUTPUT_DIR`` only. The results
keep scores, hashes and sizes, and quote nothing but manifest values.
"""

import hashlib
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path

import httpx
from lxml import html as lxml_html

from bench.corpus import (
    RENDERED,
    REPLAY,
    SNAPSHOTS,
    STATIC,
    Case,
    SkippedError,
    TextPageError,
    check_html,
    check_replayable,
    extra_urls_sha256,
    has_input,
    load_page,
    manifest_sha256,
)
from bench.extractors.pipeline import with_prepass
from bench.extractors.remote import JinaReader
from bench.model import Extraction, ExtractorError, HarvestSubject, Status, Subject
from bench.scoring import Assertion, not_applicable, score


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / ".cache" / "bench" / "output"
SCHEMA = 1


@dataclass(frozen=True)
class Config:
    subject: Subject | HarvestSubject
    """Without the pre-pass: ``prepass`` adds it. A ``HarvestSubject`` reads ``REPLAY``."""
    prepass: bool
    """Whether webharvest's pre-pass runs before the subject (``with_prepass``)."""
    input: str = STATIC

    def __post_init__(self) -> None:
        harvests = isinstance(self.subject, HarvestSubject)
        if harvests != (self.input == REPLAY):
            raise ValueError(f"{self.id}: a HarvestSubject reads {REPLAY}, and only it")
        if harvests and self.prepass:
            raise ValueError(
                f"{self.id}: a HarvestSubject runs webharvest's own pre-pass"
            )

    @property
    def id(self) -> str:
        return f"{self.subject.name}{'+pp' if self.prepass else ''}@{self.input}"

    @property
    def measured(self) -> Subject | HarvestSubject:
        """The subject as this config runs it, with the pre-pass if any."""
        if self.prepass and not isinstance(self.subject, HarvestSubject):
            return with_prepass(self.subject)
        return self.subject

    def describe(self) -> dict:
        """The config as the results keep it; ``extractor`` is the subject's name."""
        return {
            "extractor": self.subject.name,
            "family": self.subject.family,
            "version": self.subject.version(),
            "prepass": self.prepass,
            "input": self.input,
            "command": self.measured.command,
        }


@dataclass(frozen=True)
class Outcome:
    """One config on one case."""

    case: str
    config: str
    status: Status
    reason: str | None
    output_sha256: str | None
    output_chars: int | None
    assertions: list[dict]
    seconds: float
    pipeline_diagnostics: list[str] | None = None
    """What webharvest's pipeline reported (``Extraction.pipeline_diagnostics``); not scored."""

    def record(self) -> dict:
        """The outcome as the results files keep it: without the runtime, which varies.

        ``pipeline_diagnostics`` only for a subject that reports, so the other records keep
        their shape.
        """
        return {
            key: value
            for key, value in asdict(self).items()
            if key != "seconds"
            and not (key == "pipeline_diagnostics" and value is None)
        }


def _applies(config: Config, case: Case) -> bool:
    return config.input != RENDERED or has_input(case, RENDERED)


def run_one(
    config: Config,
    case: Case,
    output_dir: Path = OUTPUT_DIR,
    snapshots: Path = SNAPSHOTS,
) -> Outcome:
    subject = config.measured
    try:
        if isinstance(subject, HarvestSubject):
            check_replayable(case, snapshots)
            page_url, extract = case.url, partial(subject.harvest, case)
        else:
            check_html(case, snapshots)
            page, _ = load_page(case, config.input, snapshots)
            page_url, extract = page.url, partial(subject.extract, page)
    except TextPageError as text_page:
        return _skipped(case, config, text_page, not_applicable(case.expect, case.url))
    except SkippedError as skipped:
        return _skipped(case, config, skipped, [])

    return _outcome(case, page_url, extract, output_dir / config.id)


def _skipped(
    case: Case, config: Config, reason: SkippedError, assertions: list[Assertion]
) -> Outcome:
    return Outcome(
        case.id,
        config.id,
        Status.SKIPPED,
        str(reason),
        None,
        None,
        [asdict(assertion) for assertion in assertions],
        0.0,
    )


def _outcome(
    case: Case, page_url: str, extract: Callable[[], Extraction], config_dir: Path
) -> Outcome:
    """Time ``extract``, keep its Markdown in ``config_dir`` and score it.

    ``config_dir`` is the config's output directory, named after the config id.
    """
    status, reason = Status.OK, None
    started = time.perf_counter()
    try:
        extraction = extract()
    except ExtractorError as error:
        status, reason, extraction = Status.ERROR, str(error), Extraction(markdown="")
    seconds = time.perf_counter() - started
    config_dir.mkdir(parents=True, exist_ok=True)
    destination = config_dir / f"{case.id}.md"
    destination.write_text(extraction.markdown, encoding="utf-8")
    assertions = [
        asdict(assertion) for assertion in score(case.expect, extraction, page_url)
    ]
    digest = hashlib.sha256(extraction.markdown.encode()).hexdigest()
    return Outcome(
        case.id,
        config_dir.name,
        status,
        reason,
        digest,
        len(extraction.markdown),
        assertions,
        seconds,
        None
        if extraction.pipeline_diagnostics is None
        else list(extraction.pipeline_diagnostics),
    )


def _own_lxml_dictionary() -> None:
    """Give the calling pool thread its own libxml2 string dictionary.

    lxml gives a thread, on its first parse, the dictionary of the parser it
    parses with. A parser shared between threads (readability-lxml's,
    trafilatura's) holds the dictionary of the last thread
    that used it, so threads whose first parse is through it end up sharing one,
    and libxml2 dictionaries are not thread-safe: glibc aborts with a corrupted
    heap. A first parse through a fresh parser claims a new dictionary instead.
    """
    lxml_html.document_fromstring("<p></p>", parser=lxml_html.HTMLParser())


def run(
    configs: list[Config],
    cases: list[Case],
    *,
    jobs: int,
    run_task: Callable[[Config, Case], Outcome] = run_one,
) -> list[Outcome]:
    """Every config on every case it applies to, ordered by case then config.

    ``run_task`` runs one config on one case: ``run_one`` with its directories.
    """
    tasks = [
        (config, case) for case in cases for config in configs if _applies(config, case)
    ]
    with ThreadPoolExecutor(max_workers=jobs, initializer=_own_lxml_dictionary) as pool:
        return list(pool.map(lambda task: run_task(*task), tasks))


def corpus_fingerprint(cases: Iterable[Case], configs: list[Config]) -> dict:
    """The manifest's hash and each case's input files' hashes.

    ``REPLAY`` reads ``page.html`` and ``rendered.html``, fingerprinted with
    their inputs, and the files of the extra URLs, fingerprinted as
    ``extra_urls``.
    """
    input_kinds = {config.input for config in configs}
    inputs = sorted(input_kinds - {REPLAY})
    snapshots: dict[str, dict[str, str]] = {}
    for case in cases:
        for input_kind in inputs:
            try:
                _, digest = load_page(case, input_kind)
            except SkippedError:
                continue
            snapshots.setdefault(case.id, {})[input_kind] = digest
        if REPLAY in input_kinds and (extra := extra_urls_sha256(case)) is not None:
            snapshots.setdefault(case.id, {})["extra_urls"] = extra
    return {"manifest_sha256": manifest_sha256(), "snapshots": snapshots}


def results_document(
    configs: list[Config], cases: list[Case], outcomes: list[Outcome]
) -> dict:
    """The verified part: everything but the runtimes."""
    return {
        "schema": SCHEMA,
        "corpus": corpus_fingerprint(cases, configs),
        "configs": [{"id": config.id, **config.describe()} for config in configs],
        "results": [outcome.record() for outcome in outcomes],
    }


def timings_document(outcomes: list[Outcome], *, jobs: int) -> dict:
    timings: dict[str, dict[str, float]] = {}
    for outcome in outcomes:
        if outcome.status != Status.SKIPPED:
            timings.setdefault(outcome.config, {})[outcome.case] = round(
                outcome.seconds, 3
            )
    return {"jobs": jobs, "seconds": timings}


def run_live(
    service: JinaReader, client: httpx.Client, cases: list[Case]
) -> list[Outcome]:
    """A remote ceiling on the live URL of every case but the discovery ones."""
    config_dir = OUTPUT_DIR / f"{service.name}@live"
    return [
        _outcome(
            case, case.url, partial(service.extract_live, client, case.url), config_dir
        )
        for case in cases
        if case.kind != "discovery"
    ]


class StaleCacheError(Exception):
    """A cached ceiling output is not the one its record scored."""


def rescore_live(
    service_name: str,
    records: list[dict],
    cases: list[Case],
    output_dir: Path = OUTPUT_DIR,
) -> list[Outcome]:
    """Score a ceiling's cached Markdown again with the current rules, offline.

    The cache keeps the body only, so the service's metadata is lost: those
    assertions become ``n/a``. Everything else in each record is kept.
    """
    config_dir = output_dir / f"{service_name}@live"
    by_id = {case.id: case for case in cases}
    outcomes = []
    for record in records:
        case = by_id[record["case"]]
        markdown = (config_dir / f"{case.id}.md").read_text(encoding="utf-8")
        if hashlib.sha256(markdown.encode()).hexdigest() != record["output_sha256"]:
            raise StaleCacheError(
                f"{config_dir.name}/{case.id}.md is not the output that was scored"
            )
        assertions = [
            asdict(assertion)
            for assertion in score(case.expect, Extraction(markdown=markdown), case.url)
        ]
        outcomes.append(
            Outcome(
                case.id,
                record["config"],
                Status(record["status"]),
                record["reason"],
                record["output_sha256"],
                record["output_chars"],
                assertions,
                0.0,
            )
        )
    return outcomes
