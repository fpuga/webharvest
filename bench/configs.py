"""The benchmarked configs: the shortlist of research 02, built here and only here."""

from bench.corpus import RENDERED
from bench.extractors.derived import BodyPlusDeclaredMetadata, BodyPlusMetadata
from bench.extractors.node import DEFUDDLE, READABILITY_TURNDOWN, Mdream
from bench.extractors.python_libs import (
    HARVEST_WEB_FLAGS,
    MarkItDownFullPage,
    ReadabilityXberg,
    ScopeMarkdownify,
    ScopeXberg,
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
PINNED = (HARVEST_WEB, TRAFILATURA_2_3_1)
"""Run in their own uv environment, offline: ``bench/install.sh`` installs them."""
TRAFILATURA = Trafilatura(name="trafilatura", options=FULL_FLAGS)
TRAFILATURA_RECALL = Trafilatura(
    name="trafilatura-recall", options={**FULL_FLAGS, "recall": True}
)


SCOPE_HTMD = ScopeHtmd()
MDREAM = Mdream()
LOCAL_EXTRACTORS = (
    TRAFILATURA,
    TRAFILATURA_RECALL,
    DEFUDDLE,
    READABILITY_TURNDOWN,
    ReadabilityXberg(),
    SCOPE_HTMD,
    MDREAM,
    MarkItDownFullPage(),
)
"""Rows 1-7 of the research 02 shortlist."""

HEADLESS = (SCOPE_HTMD, MDREAM, DEFUDDLE)
"""Row 8, on the saved rendered DOM of the `har: true` cases, with and without the pre-pass.

The two best static configs of rows 1-6 in the 2026-12-11 run (bench/RESULTS.md),
plus defuddle, the best main-content extractor, one assertion behind mdream.
"""


SCOPE_MARKDOWNIFY = ScopeMarkdownify()
SCOPE_CONVERTERS = (SCOPE_MARKDOWNIFY, ScopeXberg())
"""Converters that ship as Python packages, on htmd's scope (ticket 06).

htmd ships only as a binary built with cargo, and markitdown pulls in magika and
onnxruntime: these two would ship with webharvest's wheel. Measured with the
pre-pass, on both inputs, like the 06 candidate. Last in the list, so the
codes of the configs before them keep their meaning.
"""


def offline_configs() -> list[Config]:
    """Every config that runs from the snapshots, in report order."""
    return [
        Config(HARVEST_WEB, prepass=None),
        Config(TRAFILATURA_2_3_1, prepass=None),
        *(Config(extractor, prepass=None) for extractor in LOCAL_EXTRACTORS),
        *(Config(extractor, prepass=prepass) for extractor in LOCAL_EXTRACTORS),
        *(Config(extractor, prepass=None, input=RENDERED) for extractor in HEADLESS),
        *(Config(extractor, prepass=prepass, input=RENDERED) for extractor in HEADLESS),
        Config(BodyPlusMetadata(body=SCOPE_HTMD), prepass=prepass),
        *(Config(extractor, prepass=prepass) for extractor in SCOPE_CONVERTERS),
        *(
            Config(extractor, prepass=prepass, input=RENDERED)
            for extractor in SCOPE_CONVERTERS
        ),
        Config(BodyPlusDeclaredMetadata(body=SCOPE_MARKDOWNIFY), prepass=prepass),
    ]
