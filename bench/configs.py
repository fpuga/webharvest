"""The benchmarked configs: the shortlist of research 02, built here and only here."""

from bench.extractors.python_libs import HARVEST_WEB_FLAGS, Trafilatura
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


def offline_configs() -> list[Config]:
    """Every config that runs from the snapshots, in report order."""
    return [
        Config(HARVEST_WEB, prepass=None),
        Config(TRAFILATURA_2_3_1, prepass=None),
        Config(TRAFILATURA, prepass=None),
        Config(TRAFILATURA_RECALL, prepass=None),
    ]
