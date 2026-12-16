import multiprocessing
import threading

import pytest
from lxml import html as lxml_html

from webharvest.dom import parse


pytestmark = pytest.mark.integration

THREADS = 8


def _parse_then_intern_names(start: threading.Barrier, n: int) -> None:
    start.wait()
    parse("<p>first</p>", "https://example.com/")
    own = lxml_html.HTMLParser(encoding="utf-8")
    for i in range(300):
        tags = "".join(
            f"<x{n}a{i}b{j} data-{n}-{i}-{j}='v'>t</x{n}a{i}b{j}>" for j in range(30)
        )
        lxml_html.document_fromstring(f"<div>{tags}</div>".encode(), parser=own)


def _threads_whose_first_parse_is_dom_parse() -> None:
    """Run in a fresh process: its threads have never used lxml."""
    parse("<p>main</p>", "https://example.com/")
    start = threading.Barrier(THREADS)
    threads = [
        threading.Thread(target=_parse_then_intern_names, args=(start, n))
        for n in range(THREADS)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


class TestParseFromThreads:
    def test_threads_whose_first_parse_is_dom_parse_do_not_crash(self):
        # Ticket 17: a thread adopts the libxml2 dictionary of the first parser
        # it uses; a parser shared between threads hands it another thread's,
        # which they then corrupt. A native abort kills the process.
        child = multiprocessing.get_context("spawn").Process(
            target=_threads_whose_first_parse_is_dom_parse
        )
        child.start()
        child.join(timeout=60)
        if child.is_alive():
            child.kill()
        assert child.exitcode == 0
