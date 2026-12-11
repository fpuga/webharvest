"""Run configs over corpus cases and score them.

A config is an extractor, with or without the DOM pre-pass, on one input (the
static ``page.html`` or the headless ``rendered.html``). Extracted Markdown is
third-party content: it goes to the gitignored ``OUTPUT_DIR`` only. The results
keep scores, hashes and sizes, and quote nothing but manifest values.
"""

import hashlib
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

from bench.corpus import (
    SNAPSHOTS,
    STATIC,
    Case,
    SkippedError,
    has_input,
    load_page,
    manifest_sha256,
)
from bench.extractors.remote import JinaReader
from bench.model import Extraction, Extractor, ExtractorError, Page
from bench.scoring import score


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / ".cache" / "bench" / "output"
SCHEMA = 1

Prepass = Callable[[str, str], str]
"""``(html, page_url) -> html``."""


@dataclass(frozen=True)
class Config:
    extractor: Extractor
    prepass: Prepass | None
    input: str = STATIC

    @property
    def id(self) -> str:
        return f"{self.extractor.name}{'+pp' if self.prepass else ''}@{self.input}"

    def describe(self) -> dict:
        return {
            "extractor": self.extractor.name,
            "family": self.extractor.family,
            "version": self.extractor.version(),
            "prepass": self.prepass is not None,
            "input": self.input,
            "command": self.extractor.command,
        }


@dataclass(frozen=True)
class Outcome:
    """One config on one case."""

    case: str
    config: str
    status: str
    """``ok``, ``error`` or ``skipped``."""
    reason: str | None
    output_sha256: str | None
    output_chars: int | None
    assertions: list[dict]
    seconds: float


def _applies(config: Config, case: Case) -> bool:
    return config.input == STATIC or has_input(case, config.input)


def run_one(
    config: Config,
    case: Case,
    output_dir: Path = OUTPUT_DIR,
    snapshots: Path = SNAPSHOTS,
) -> Outcome:
    try:
        page, _ = load_page(case, config.input, snapshots)
    except SkippedError as skipped:
        return Outcome(case.id, config.id, "skipped", str(skipped), None, None, [], 0.0)
    status, reason = "ok", None
    started = time.perf_counter()
    try:
        if config.prepass is not None:
            page = Page(page.case_id, page.url, config.prepass(page.html, page.url))
        extraction = config.extractor.extract(page)
    except ExtractorError as error:
        status, reason, extraction = "error", str(error), Extraction(markdown="")
    seconds = time.perf_counter() - started
    destination = output_dir / config.id / f"{case.id}.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(extraction.markdown, encoding="utf-8")
    assertions = [
        asdict(assertion) for assertion in score(case.expect, extraction, page.url)
    ]
    digest = hashlib.sha256(extraction.markdown.encode()).hexdigest()
    return Outcome(
        case.id,
        config.id,
        status,
        reason,
        digest,
        len(extraction.markdown),
        assertions,
        seconds,
    )


def run(configs: list[Config], cases: list[Case], *, jobs: int) -> list[Outcome]:
    """Every config on every case it applies to, ordered by case then config."""
    tasks = [
        (config, case) for case in cases for config in configs if _applies(config, case)
    ]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(lambda task: run_one(*task), tasks))


def corpus_fingerprint(cases: Iterable[Case], configs: list[Config]) -> dict:
    inputs = sorted({config.input for config in configs})
    snapshots: dict[str, dict[str, str]] = {}
    for case in cases:
        for input_kind in inputs:
            try:
                _, digest = load_page(case, input_kind)
            except SkippedError:
                continue
            snapshots.setdefault(case.id, {})[input_kind] = digest
    return {"manifest_sha256": manifest_sha256(), "snapshots": snapshots}


def results_document(
    configs: list[Config], cases: list[Case], outcomes: list[Outcome]
) -> dict:
    """The verified part: everything but the runtimes."""
    return {
        "schema": SCHEMA,
        "corpus": corpus_fingerprint(cases, configs),
        "configs": [{"id": config.id, **config.describe()} for config in configs],
        "results": [
            {key: value for key, value in asdict(outcome).items() if key != "seconds"}
            for outcome in outcomes
        ],
    }


def timings_document(outcomes: list[Outcome], *, jobs: int) -> dict:
    timings: dict[str, dict[str, float]] = {}
    for outcome in outcomes:
        if outcome.status != "skipped":
            timings.setdefault(outcome.config, {})[outcome.case] = round(
                outcome.seconds, 3
            )
    return {"jobs": jobs, "seconds": timings}


def run_live(
    service: JinaReader, client: httpx.Client, cases: list[Case]
) -> list[Outcome]:
    """A remote ceiling on the live URL of every case but the discovery ones."""
    outcomes = []
    config = f"{service.name}@live"
    for case in cases:
        if case.kind == "discovery":
            continue
        status, reason = "ok", None
        started = time.perf_counter()
        try:
            extraction = service.extract_live(client, case.url)
        except ExtractorError as error:
            status, reason, extraction = "error", str(error), Extraction(markdown="")
        seconds = time.perf_counter() - started
        destination = OUTPUT_DIR / config / f"{case.id}.md"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(extraction.markdown, encoding="utf-8")
        assertions = [asdict(a) for a in score(case.expect, extraction, case.url)]
        digest = hashlib.sha256(extraction.markdown.encode()).hexdigest()
        outcomes.append(
            Outcome(
                case.id,
                config,
                status,
                reason,
                digest,
                len(extraction.markdown),
                assertions,
                seconds,
            )
        )
    return outcomes
