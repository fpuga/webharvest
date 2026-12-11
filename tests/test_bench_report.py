import pytest

from bench.report import p90


pytestmark = pytest.mark.unit


class TestP90:
    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            ([5.0], 5.0),
            ([float(n) for n in range(1, 11)], 9.0),
            ([float(n) for n in range(1, 21)], 18.0),
            ([float(n) for n in range(1, 40)], 36.0),
        ],
    )
    def test_nearest_rank(self, seconds, expected):
        # Nearest rank: the ceil(0.9 * n)-th smallest value.
        assert p90(list(reversed(seconds))) == expected
