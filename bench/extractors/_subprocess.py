"""Run an extractor binary with the page HTML on stdin."""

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
