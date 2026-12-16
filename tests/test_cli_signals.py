"""Signals stop a real ``webharvest`` process as the output contract says.

``integration``: each test runs the installed command in a child process, the
only way to deliver a signal without stopping pytest itself.
"""

import json
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.helpers import unanswered_connect_server


pytestmark = pytest.mark.integration

COMMAND = Path(sys.executable).with_name("webharvest")
STARTUP_SECONDS = 10.0


def wait_for(path: Path) -> None:
    deadline = time.monotonic() + STARTUP_SECONDS
    while not path.exists():
        if time.monotonic() > deadline:
            pytest.fail(f"{path} was not written within {STARTUP_SECONDS} s")
        time.sleep(0.05)


@pytest.mark.parametrize("signal_number", [signal.SIGINT, signal.SIGTERM])
def test_a_signal_during_a_fetch_exits_2_with_the_manifest_written(
    tmp_path, signal_number
):
    manifest = tmp_path / "manifest.json"
    with unanswered_connect_server() as url:
        process = subprocess.Popen(  # noqa: S603  (the installed command, a local URL)
            [COMMAND, "page", url, "--out-dir", tmp_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        wait_for(manifest)
        process.send_signal(signal_number)
        _, stderr = process.communicate(timeout=STARTUP_SECONDS)

    assert process.returncode == 2
    assert (
        stderr == f"webharvest: error: interrupted; {manifest} holds the pages done\n"
    )
    assert json.loads(manifest.read_text(encoding="utf-8"))["pages"] == []
