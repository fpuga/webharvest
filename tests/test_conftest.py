"""Tests for the tier check of `tests/conftest.py`."""

from types import SimpleNamespace
from typing import cast

import pytest

from tests.conftest import pytest_collection_modifyitems


pytestmark = pytest.mark.unit


class _Item(SimpleNamespace):
    def iter_markers(self):
        return [SimpleNamespace(name=mark) for mark in self.marks]

    def add_marker(self, marker):
        self.added.append(marker)


def _item(nodeid: str, *marks: str) -> pytest.Item:
    return cast("pytest.Item", _Item(nodeid=nodeid, marks=list(marks), added=[]))


def test_accepts_tests_with_one_tier_and_other_marks() -> None:
    items = [
        _item("a.py::test_a", "unit", "parametrize"),
        _item("b.py::test_b", "integration"),
    ]

    pytest_collection_modifyitems(items)


def test_refuses_and_lists_tests_without_a_tier_or_with_two() -> None:
    items = [
        _item("a.py::test_a", "unit"),
        _item("b.py::test_b", "parametrize"),
        _item("c.py::test_c", "unit", "integration"),
    ]

    with pytest.raises(pytest.UsageError) as raised:
        pytest_collection_modifyitems(items)

    message = str(raised.value)
    assert "a.py::test_a" not in message
    assert "b.py::test_b: no tier" in message
    assert "c.py::test_c: integration, unit" in message


def test_skips_network_tests_unless_opted_in(monkeypatch) -> None:
    monkeypatch.delenv("RUN_NETWORK_TESTS", raising=False)
    network, unit = _item("n.py::test_n", "network"), _item("u.py::test_u", "unit")

    pytest_collection_modifyitems([network, unit])

    assert [mark.name for mark in network.added] == ["skip"]
    assert unit.added == []


def test_runs_network_tests_when_opted_in(monkeypatch) -> None:
    monkeypatch.setenv("RUN_NETWORK_TESTS", "1")
    network = _item("n.py::test_n", "network")

    pytest_collection_modifyitems([network])

    assert network.added == []
