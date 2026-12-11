"""Run an extractor binary with the page HTML on stdin, and read what it prints."""

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

from bench.model import ExtractorError


TIMEOUT_S = 120


def run_tool(
    command: Sequence[str | Path], stdin: str, *, cwd: Path | None = None
) -> str:
    """Return the tool's stdout; raise ``ExtractorError`` on failure or timeout."""
    try:
        completed = subprocess.run(  # noqa: S603  (commands are built from constants)
            [str(part) for part in command],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_S,
            cwd=cwd,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ExtractorError(f"timed out after {TIMEOUT_S} s") from None
    except FileNotFoundError:
        raise ExtractorError(f"{command[0]} not found: run bench/install.sh") from None
    if completed.returncode != 0:
        last_line = (completed.stderr.strip().splitlines() or ["no stderr"])[-1]
        raise ExtractorError(f"exit {completed.returncode}: {last_line[:200]}")
    return completed.stdout


def read_json_object(stdout: str, keys: Sequence[str]) -> dict:
    """Return the JSON object a tool printed; raise ``ExtractorError`` if it lacks ``keys``."""
    try:
        output = json.loads(stdout)
    except json.JSONDecodeError as error:
        raise ExtractorError(f"unreadable output: {error}: {stdout[:80]!r}") from None
    if not isinstance(output, dict):
        raise ExtractorError(f"unreadable output: not a JSON object: {stdout[:80]!r}")
    if missing := [key for key in keys if key not in output]:
        raise ExtractorError(f"unreadable output: missing {', '.join(missing)}")
    return output
