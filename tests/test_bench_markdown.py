import pytest

from bench.markdown import plain


pytestmark = pytest.mark.unit


class TestPlain:
    def test_removes_backslash_escapes_and_collapses_ascii_whitespace(self):
        assert plain("snake\\_case  \n\t<a \\<b>") == "snake_case <a <b>"

    def test_keeps_nbsp(self):
        assert plain("a\xa0 b") == "a\xa0 b"
