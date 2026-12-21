"""Benchmark runner: ``uv run python -m bench {run,report,verify,rescore-ceiling}``.

The composition root of the benchmark: the only module that prints, builds the
configs and writes the results files. See ``bench/README.md``.
"""

import argparse
import difflib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from bench import report
from bench.configs import offline_configs
from bench.corpus import Case, load_cases
from bench.extractors.remote import JinaReader
from bench.model import ExtractorError, Status
from bench.runner import (
    Config,
    Outcome,
    StaleCacheError,
    rescore_live,
    results_document,
    run,
    run_live,
    timings_document,
)


RESULTS_DIR = Path(__file__).resolve().parent / "results"
RESULTS = RESULTS_DIR / "results.json"
TIMINGS = RESULTS_DIR / "timings.json"
CEILINGS = RESULTS_DIR / "ceilings.json"
RESULTS_MD = Path(__file__).resolve().parent / "RESULTS.md"


def _dump(document: dict) -> str:
    return json.dumps(document, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def _load(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _select[T: (Config, Case)](
    items: list[T], wanted: list[str] | None, kind: str
) -> list[T]:
    """The items whose id is ``wanted``, all of them if nothing is; exit on an unknown id."""
    if not wanted:
        return items
    unknown = set(wanted) - {item.id for item in items}
    if unknown:
        sys.exit(f"unknown {kind}: {', '.join(sorted(unknown))}")
    return [item for item in items if item.id in wanted]


def _check_tools(configs: list[Config]) -> None:
    """Exit before running if a config's tool is missing (its version is unreadable)."""
    for config in configs:
        try:
            config.subject.version()
        except ExtractorError as error:
            sys.exit(f"{config.id}: {error}")


def _print_failures(outcomes: list[Outcome]) -> None:
    for outcome in outcomes:
        failed = [a for a in outcome.assertions if a["outcome"] == "fail"]
        passed = sum(a["outcome"] == "pass" for a in outcome.assertions)
        status = (
            outcome.status
            if outcome.status != Status.OK
            else f"{passed}/{passed + len(failed)}"
        )
        sys.stdout.write(
            f"{outcome.case}  {outcome.config}  {status}  {outcome.reason or ''}\n"
        )
        for assertion in failed:
            sys.stdout.write(
                f"    ✗ {assertion['key']}: {assertion['target']}  {assertion['detail']}\n"
            )


def command_run(args: argparse.Namespace) -> int:
    filtered = bool(args.config or args.case)
    if args.live and filtered:
        sys.exit("--live runs the ceiling on every case: leave out --case and --config")
    corpus = load_cases()
    configs = _select(offline_configs(corpus), args.config, "config")
    cases = _select(corpus, args.case, "case")
    _check_tools(configs)
    outcomes = run(configs, cases, jobs=args.jobs)
    if filtered:
        _print_failures(outcomes)
        sys.stdout.write("Filtered run: results files left unchanged.\n")
        return 0
    RESULTS_DIR.mkdir(exist_ok=True)
    RESULTS.write_text(
        _dump(results_document(configs, cases, outcomes)), encoding="utf-8"
    )
    TIMINGS.write_text(
        _dump(timings_document(outcomes, jobs=args.jobs)), encoding="utf-8"
    )
    if args.live:
        CEILINGS.write_text(_dump(_ceilings(cases)), encoding="utf-8")
    return command_report(args)


def _ceilings(cases: list) -> dict:
    """Run Jina Reader on the live URLs: network, throttled, not verified."""
    service = JinaReader()
    sys.stdout.write(f"Fetching {len(cases)} live URLs through {service.name}…\n")
    with httpx.Client(follow_redirects=True) as client:
        outcomes = run_live(service, client, cases)
    return {
        "fetched_on": datetime.now(UTC).date().isoformat(),
        "service": service.name,
        "results": [outcome.record() for outcome in outcomes],
    }


def command_rescore_ceiling(args: argparse.Namespace) -> int:
    """Re-score the cached ceiling Markdown with the current scorer: no network."""
    ceilings = _load(CEILINGS)
    if ceilings is None:
        sys.exit(
            f"{CEILINGS} is missing: run `uv run python -m bench run --live` first"
        )
    try:
        outcomes = rescore_live(ceilings["service"], ceilings["results"], load_cases())
    except (StaleCacheError, FileNotFoundError) as error:
        sys.exit(f"{error}: run `uv run python -m bench run --live` instead")
    ceilings["results"] = [outcome.record() for outcome in outcomes]
    ceilings["rescored_on"] = datetime.now(UTC).date().isoformat()
    CEILINGS.write_text(_dump(ceilings), encoding="utf-8")
    return command_report(args)


def command_report(_args: argparse.Namespace) -> int:
    results = _load(RESULTS)
    if results is None:
        sys.exit(f"{RESULTS} is missing: run `uv run python -m bench run` first")
    markdown = report.render(results, _load(TIMINGS), _load(CEILINGS), load_cases())
    RESULTS_MD.write_text(markdown, encoding="utf-8")
    sys.stdout.write(f"Wrote {RESULTS_MD.relative_to(Path.cwd())}\n")
    return 0


def command_verify(args: argparse.Namespace) -> int:
    committed = RESULTS.read_text(encoding="utf-8") if RESULTS.exists() else ""
    cases = load_cases()
    configs = offline_configs(cases)
    _check_tools(configs)
    fresh = _dump(results_document(configs, cases, run(configs, cases, jobs=args.jobs)))
    if fresh == committed:
        sys.stdout.write("bench verify: results.json is up to date.\n")
        return 0
    diff = difflib.unified_diff(
        committed.splitlines(keepends=True),
        fresh.splitlines(keepends=True),
        "committed",
        "re-run",
    )
    sys.stdout.writelines(diff)
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m bench", description=__doc__.splitlines()[0]
    )
    commands = parser.add_subparsers(dest="command", required=True)
    jobs = argparse.ArgumentParser(add_help=False)
    jobs.add_argument(
        "--jobs",
        type=int,
        default=max(1, (os.cpu_count() or 2) // 2),
        help="parallel extractions",
    )

    run_parser = commands.add_parser(
        "run", parents=[jobs], help="run every offline config and write the results"
    )
    run_parser.add_argument(
        "--config", action="append", help="only this config id; prints, writes nothing"
    )
    run_parser.add_argument(
        "--case", action="append", help="only this case id; prints, writes nothing"
    )
    run_parser.add_argument(
        "--live",
        action="store_true",
        help="also run the Jina Reader ceiling on the live URLs (network, ~4 s a page)",
    )
    run_parser.set_defaults(handler=command_run)

    commands.add_parser("report", help="regenerate bench/RESULTS.md").set_defaults(
        handler=command_report
    )

    commands.add_parser(
        "rescore-ceiling",
        help="re-score the cached ceiling Markdown with the current scorer (no network)",
    ).set_defaults(handler=command_rescore_ceiling)

    verify_parser = commands.add_parser(
        "verify", parents=[jobs], help="re-run offline and diff results.json"
    )
    verify_parser.set_defaults(handler=command_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
