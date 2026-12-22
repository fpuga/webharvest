"""The benchmarked configs: the shortlist of research 02, built here and only here."""

from dataclasses import replace

from bench.corpus import RENDERED, REPLAY, Case
from bench.extractors.derived import BodyPlusMetadata
from bench.extractors.harvest import WebharvestSubject
from bench.extractors.node import DEFUDDLE, READABILITY_TURNDOWN, Mdream
from bench.extractors.pipeline import ExtractorSubject
from bench.extractors.python_libs import (
    HARVEST_WEB_FLAGS,
    MarkItDownFullPage,
    ReadabilityXberg,
    Trafilatura,
    Xberg,
)
from bench.extractors.rust import HTMD
from bench.runner import Config
from webharvest.extract import DEFAULT_EXTRACTOR
from webharvest.loss import LossDetector


FULL_FLAGS = {"formatting": True, "links": True, "images": True}

HARVEST_WEB = Trafilatura(name="harvest_web", options=HARVEST_WEB_FLAGS, pinned="2.3.1")
"""The baseline: trafilatura as ``harvest_web.py``, webharvest's predecessor, ran it."""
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


EXTRACTOR_WITHOUT_PREPASS = replace(DEFAULT_EXTRACTOR, prepass=())
"""``DEFAULT_EXTRACTOR`` minus its pre-pass, which a ``+pp`` config adds back.

A config's subject never carries the pre-pass itself (``Config.subject``), so
``scope-markdownify+pp`` runs exactly ``DEFAULT_EXTRACTOR``.
"""
PIPELINE_HTMD = ExtractorSubject(
    "scope-htmd", replace(EXTRACTOR_WITHOUT_PREPASS, converter=HTMD)
)
"""webharvest's pipeline with htmd as its converter (the ``scope-*`` ids predate "main content")."""
MDREAM = Mdream()
LOCAL_EXTRACTORS = (
    TRAFILATURA,
    TRAFILATURA_RECALL,
    DEFUDDLE,
    READABILITY_TURNDOWN,
    ReadabilityXberg(),
    PIPELINE_HTMD,
    MDREAM,
    MarkItDownFullPage(),
)
"""Rows 1-7 of the research 02 shortlist."""

HEADLESS = (PIPELINE_HTMD, MDREAM, DEFUDDLE)
"""Row 8, on the saved rendered DOM of the `har: true` cases, with and without the pre-pass.

The two best static configs of rows 1-6 in the 2026-12-11 run (bench/RESULTS.md),
plus defuddle, the best main-content extractor, one assertion behind mdream.
"""


PIPELINE_MARKDOWNIFY = ExtractorSubject("scope-markdownify", EXTRACTOR_WITHOUT_PREPASS)
PIPELINE_PYTHON_CONVERTERS = (
    PIPELINE_MARKDOWNIFY,
    ExtractorSubject(
        "scope-xberg", replace(EXTRACTOR_WITHOUT_PREPASS, converter=Xberg())
    ),
)
"""Converters that ship as Python packages, on the same main content as htmd (ticket 06).

htmd ships only as a binary built with cargo, and markitdown pulls in magika and
onnxruntime: these two would ship with webharvest's wheel. Measured with the
pre-pass, on both inputs, like the 06 candidate.
"""


PIPELINE_WITH_METADATA = ExtractorSubject(
    "scope-markdownify+meta", EXTRACTOR_WITHOUT_PREPASS, metadata=True
)
"""webharvest's pipeline reporting the metadata it reads (ticket 06, §6).

Its id is that of the derived ``+meta`` row it replaced in ticket 26.
"""


ANY_LOSS = LossDetector(min_text_coverage=1.0, min_count=1, max_lost_share=0.0)
"""A loss detector that reports any loss at all, with each check's value (ticket 28)."""
PIPELINE_ANY_LOSS = ExtractorSubject(
    "scope-markdownify-any-loss", replace(EXTRACTOR_WITHOUT_PREPASS, loss=ANY_LOSS)
)
"""The loss detector's calibration: ``DEFAULT_EXTRACTOR`` reporting every check below perfect.

Its Markdown is ``scope-markdownify``'s. What it reports shows how far each page
is from the thresholds of ``DEFAULT_LOSS_DETECTOR``, which ``scope-markdownify``
itself runs, and ``verify`` sees any of it move.
"""


def offline_configs(cases: list[Case]) -> list[Config]:
    """Every config that runs from the snapshots of ``cases``, in report order."""
    return [
        Config(HARVEST_WEB, prepass=False),
        Config(TRAFILATURA_2_3_1, prepass=False),
        *(Config(subject, prepass=False) for subject in LOCAL_EXTRACTORS),
        *(Config(subject, prepass=True) for subject in LOCAL_EXTRACTORS),
        *(Config(subject, prepass=False, input=RENDERED) for subject in HEADLESS),
        *(Config(subject, prepass=True, input=RENDERED) for subject in HEADLESS),
        Config(BodyPlusMetadata(body=PIPELINE_HTMD), prepass=True),
        *(Config(subject, prepass=True) for subject in PIPELINE_PYTHON_CONVERTERS),
        *(
            Config(subject, prepass=True, input=RENDERED)
            for subject in PIPELINE_PYTHON_CONVERTERS
        ),
        Config(PIPELINE_WITH_METADATA, prepass=True),
        Config(PIPELINE_ANY_LOSS, prepass=True),
        Config(PIPELINE_ANY_LOSS, prepass=True, input=RENDERED),
        Config(WebharvestSubject(cases), prepass=False, input=REPLAY),
    ]
