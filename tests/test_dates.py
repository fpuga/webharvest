from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from webharvest.dates import iso_8601, read_date, timestamp


pytestmark = pytest.mark.unit

MADRID_WINTER = timezone(timedelta(hours=1))


def written(text: str) -> str | None:
    """``text`` read as a page date and written as the frontmatter writes it."""
    value = read_date(text)
    return None if value is None else iso_8601(value)


class TestReadDate:
    def test_a_date_is_a_date(self):
        value = read_date("2026-01-02")

        assert (type(value), value) == (date, date(2026, 1, 2))

    def test_a_date_time_with_an_offset_keeps_it(self):
        value = read_date("2026-08-30T21:09:30-07:00")

        assert isinstance(value, datetime)
        assert value.utcoffset() == timedelta(hours=-7)

    @pytest.mark.parametrize(
        "text", ["2026-11-19T14:06:20.852311", "2026-11-19 14:06", "20261119T1406"]
    )
    def test_a_date_time_without_offset_is_its_date(self, text):
        value = read_date(text)

        assert (type(value), value) == (date, date(2026, 11, 19))

    @pytest.mark.parametrize(
        "text",
        [
            "2025-12-10T24:00:00",
            "2025-12-10 24:00",
            "20251210T2400",
            "2025-W50-3T24:00",
        ],
    )
    def test_24_00_without_offset_is_the_date_written(self, text):
        # Python reads 24:00 as 00:00 of the next day; the page wrote the 10th.
        assert read_date(text) == date(2025, 12, 10)

    @pytest.mark.parametrize(
        "text",
        [
            "2025-12-24",
            "20251224",
            "2025-12-24T10:24",
            "2025-12-24T10:00:00.24",
            "2025-12-24T00:00",
        ],
    )
    def test_a_date_or_time_ending_in_24_is_not_the_end_of_a_day(self, text):
        assert read_date(text) == date(2025, 12, 24)

    def test_surrounding_whitespace_is_ignored(self):
        assert read_date(" 2026-01-02\n") == date(2026, 1, 2)

    @pytest.mark.parametrize(
        "text",
        [
            "10 December 2025",
            "10 Dec 2025",
            "10 Dec. 2025",
            "10th December 2025",
            "December 10, 2025",
            "Dec 10, 2025",
            "Dec 10 2025",
            "December 10th, 2025",
            "dec 10, 2025",
            "Wednesday, December 10, 2025",
            "Wed, 10 Dec 2025",
        ],
    )
    def test_a_date_with_the_month_as_a_word_is_read(self, text):
        value = read_date(text)

        assert (type(value), value) == (date, date(2025, 12, 10))

    def test_sept_is_september(self):
        assert read_date("Sept. 10, 2025") == date(2025, 9, 10)

    @pytest.mark.parametrize(
        ("text", "offset"),
        [
            ("Wed, 10 Dec 2025 10:00:00 GMT", timedelta(0)),
            ("Wed, 10 Dec 2025 10:00:00 UT", timedelta(0)),
            ("10 Dec 2025 10:00:00 +0530", timedelta(hours=5, minutes=30)),
            ("10 Dec 2025 10:00 -0800", timedelta(hours=-8)),
        ],
    )
    def test_an_rfc_2822_date_time_keeps_its_offset(self, text, offset):
        value = read_date(text)

        assert isinstance(value, datetime)
        assert (value.replace(tzinfo=None), value.utcoffset()) == (
            datetime(2025, 12, 10, 10, 0),
            offset,
        )

    @pytest.mark.parametrize(
        "text",
        [
            "Wed, 10 Dec 2025 10:00:00",
            "Wed, 10 Dec 2025 10:00:00 -0000",
            "Wed, 10 Dec 2025 10:00:00 CEST",
        ],
    )
    def test_an_rfc_2822_date_time_without_a_known_offset_is_its_date(self, text):
        assert read_date(text) == date(2025, 12, 10)

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "yesterday",
            "PT5M",
            "2024",
            "2026-13-01",
            "31 February 2026",
            "03/04/2025",
            "04.03.2025",
            "10 December 25",
            "Wed, 10 Dec 25 10:00:00 GMT",
            "10 Dec 2025 25:00:00 GMT",
            "10 Dec 2025 10:00:00 +9900",
            "Foo, 10 Dec 2025",
            "10 Decembre 2025",
            "2015-08-18 11:14:21 +0000 +0000",
        ],
    )
    def test_anything_else_is_not_a_date(self, text):
        assert read_date(text) is None


class TestIso8601:
    def test_a_date_is_written_as_is(self):
        assert iso_8601(date(2026, 1, 2)) == "2026-01-02"

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("2026-08-30T21:09:30-07:00", "2026-08-30T21:09:30-07:00"),
            ("2026-01-02T10:00+05:30", "2026-01-02T10:00:00+05:30"),
            ("2026-01-02T10:00:00+0000", "2026-01-02T10:00:00Z"),
            ("2015-08-18 11:14:21 +0000", "2015-08-18T11:14:21Z"),
            ("Wed, 10 Dec 2025 10:00:00 GMT", "2025-12-10T10:00:00Z"),
        ],
    )
    def test_a_date_time_is_written_to_the_second_with_its_offset(self, text, expected):
        assert written(text) == expected

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("2021-09-10T11:16:32.000Z", "2021-09-10T11:16:32Z"),
            ("2026-08-30T21:09:30.003190-07:00", "2026-08-30T21:09:30-07:00"),
        ],
    )
    def test_fractions_of_a_second_are_dropped(self, text, expected):
        assert written(text) == expected

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("2025-12-10T10:00:00+05:30:15", "2025-12-10T04:29:45Z"),
            ("2025-12-10T10:00:00+05:30:15.5", "2025-12-10T04:29:44Z"),
        ],
    )
    def test_an_offset_that_is_not_whole_minutes_is_written_in_utc(
        self, text, expected
    ):
        # ISO 8601 offsets are hours and minutes: the instant is kept in UTC.
        assert written(text) == expected


class TestTimestamp:
    def test_is_utc_to_the_second(self):
        moment = datetime(2026, 12, 16, 10, 30, 0, 123, tzinfo=MADRID_WINTER)

        assert timestamp(moment) == "2026-12-16T09:30:00Z"

    def test_a_utc_moment_is_written_with_z(self):
        assert timestamp(datetime(2026, 12, 16, 9, 30, tzinfo=UTC)) == (
            "2026-12-16T09:30:00Z"
        )
