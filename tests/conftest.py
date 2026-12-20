import os

import pytest

from tests.fakes import (
    EchoSubject,
    FakeClock,
    FakeConverter,
    FakeFetcher,
    FakeImageSink,
    FakeRenderer,
)


TIERS = ("unit", "cli", "integration", "network")
RUN_NETWORK_TESTS = "RUN_NETWORK_TESTS"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Refuse to run when a test has no tier, or more than one.

    Each test file declares its tier with `pytestmark`, or marks each test when it
    mixes tiers. The rule is in `docs/contributors/testing.md`. `network` tests are
    skipped unless `RUN_NETWORK_TESTS=1`.
    """
    wrong = [
        f"{item.nodeid}: {', '.join(tiers) or 'no tier'}"
        for item in items
        if len(tiers := _tiers_of(item)) != 1
    ]
    if wrong:
        raise pytest.UsageError(
            "Each test needs exactly one tier marker of "
            f"{', '.join(TIERS)}:\n" + "\n".join(wrong)
        )
    if os.environ.get(RUN_NETWORK_TESTS) != "1":
        skip = pytest.mark.skip(
            reason=f"live internet: set {RUN_NETWORK_TESTS}=1"
            " or run ./scripts/test.sh --network"
        )
        for item in items:
            if "network" in _tiers_of(item):
                item.add_marker(skip)


def _tiers_of(item: pytest.Item) -> list[str]:
    return sorted({mark.name for mark in item.iter_markers() if mark.name in TIERS})


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def fake_converter() -> FakeConverter:
    return FakeConverter()


@pytest.fixture
def fake_fetcher() -> FakeFetcher:
    return FakeFetcher()


@pytest.fixture
def fake_image_sink() -> FakeImageSink:
    return FakeImageSink()


@pytest.fixture
def fake_renderer() -> FakeRenderer:
    return FakeRenderer()


@pytest.fixture
def echo_subject() -> EchoSubject:
    return EchoSubject()
