"""Fixture loaders and builders shared by the tests."""

from pathlib import Path


FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(pattern: str, name: str) -> str:
    """Return the hand-reduced HTML fixture ``fixtures/<pattern>/<name>``."""
    return (FIXTURES / pattern / name).read_text(encoding="utf-8")
