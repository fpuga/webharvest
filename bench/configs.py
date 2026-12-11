"""The benchmarked configs: the shortlist of research 02, built here and only here."""

from bench.extractors.node import DEFUDDLE, READABILITY_TURNDOWN, Mdream
from bench.extractors.python_libs import (
    HARVEST_WEB_FLAGS,
    MarkItDownFullPage,
    ReadabilityXberg,
    Trafilatura,
)
from bench.extractors.rust import ScopeHtmd
from bench.prepass import prepass
from bench.runner import Config


FULL_FLAGS = {"formatting": True, "links": True, "images": True}

HARVEST_WEB = Trafilatura(name="harvest_web", options=HARVEST_WEB_FLAGS, pinned="2.3.1")
"""Today's behaviour: ``harvest_web.py``'s trafilatura version and flags."""
TRAFILATURA_2_3_1 = Trafilatura(
    name="trafilatura-2.3.1", options=FULL_FLAGS, pinned="2.3.1"
)
"""Attribution row: tells the 2.4.0 fixes apart from the effect of ``--images``."""
TRAFILATURA = Trafilatura(name="trafilatura", options=FULL_FLAGS)
TRAFILATURA_RECALL = Trafilatura(
    name="trafilatura-recall", options={**FULL_FLAGS, "recall": True}
)


LOCAL_EXTRACTORS = (
    TRAFILATURA,
    TRAFILATURA_RECALL,
    DEFUDDLE,
    READABILITY_TURNDOWN,
    ReadabilityXberg(),
    ScopeHtmd(),
    Mdream(),
    MarkItDownFullPage(),
)
"""Rows 1-7 of the research 02 shortlist."""


def offline_configs() -> list[Config]:
    """Every config that runs from the snapshots, in report order."""
    return [
        Config(HARVEST_WEB, prepass=None),
        Config(TRAFILATURA_2_3_1, prepass=None),
        *(Config(extractor, prepass=None) for extractor in LOCAL_EXTRACTORS),
        *(Config(extractor, prepass=prepass) for extractor in LOCAL_EXTRACTORS),
    ]
