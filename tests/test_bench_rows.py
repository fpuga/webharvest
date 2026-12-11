import pytest

from bench.rows import NO, OTHER, YES, RowReading, marker, read_row


pytestmark = pytest.mark.unit

TABLE = (
    "| Feature | Standard | Pro |\n"
    "| --- | --- | --- |\n"
    "| Snapshots of the schema | ✓ | ✓ |\n"
    "| Backup files | | ![Yes](/img/yes.png) |\n"
    "| Folders | ✗ | |\n"
)


class TestTables:
    def test_reads_cells_under_the_named_columns_in_their_order(self):
        assert read_row(TABLE, "Snapshots", ["Standard", "Pro"]) == RowReading(
            (YES, YES)
        )
        assert read_row(TABLE, "Backup files", ["Standard", "Pro"]).markers == (NO, YES)
        assert read_row(TABLE, "Folders", ["Pro", "Standard"]).markers == (NO, NO)

    def test_missing_row(self):
        assert read_row(TABLE, "Nowhere", ["Pro"]) == RowReading(
            problem="row not found"
        )

    def test_label_cell_is_the_first_cell_with_text(self):
        # Altova: two mobile-only icon cells precede the label cell.
        body = (
            "|  |  |  | Enterprise | Professional |\n"
            "|---|---|---|---|---|\n"
            "| ![](/e.gif) |  | Line charts | ![](/bullet_edition.png) |  |\n"
        )

        reading = read_row(body, "Line charts", ["Enterprise", "Professional"])

        assert reading.markers == (YES, NO)

    def test_label_in_a_later_cell_with_text_is_not_the_label_cell(self):
        body = "| F | A |\n|---|---|\n| Other row | Line charts |\n"

        assert read_row(body, "Line charts", ["A"]).problem == "row not found"

    def test_columns_named_in_a_row_above_the_matched_one(self):
        # ApexSQL: "ApexSQL | Redgate" above "Professional | Standard | Pro".
        body = (
            "|  |  |  |  |\n| --- | --- | --- | --- |\n"
            "|  | ApexSQL | Redgate | |\n"
            "|  | Professional | Standard | Pro |\n"
            "| [Create rollback script](/r) | ✓ |  |  |\n"
        )

        reading = read_row(
            body, "Create rollback script", ["Professional", "Standard", "Pro"]
        )

        assert reading.markers == (YES, NO, NO)

    def test_columns_named_only_in_a_row_below_the_matched_one_are_not_read(self):
        body = (
            "|  |  |\n| --- | --- |\n"
            "| Create rollback script | ✓ |\n"
            "|  | Professional |\n"
        )

        reading = read_row(body, "Create rollback script", ["Professional"])

        assert reading.problem == "column Professional not in the table header"

    def test_column_name_matches_whole_words_only(self):
        body = (
            "| Feature | ApexSQL Professional | Redgate Standard | Redgate Pro |\n"
            "|---|---|---|---|\n"
            "| Create rollback script | ✓ | | |\n"
        )

        reading = read_row(
            body, "Create rollback script", ["Professional", "Standard", "Pro"]
        )

        assert reading.markers == (YES, NO, NO)

    def test_column_name_inside_a_longer_word_is_not_found(self):
        body = "| Feature | Professional |\n|---|---|\n| Row | ✓ |\n"

        assert (
            read_row(body, "Row", ["Pro"]).problem
            == "column Pro not in the table header"
        )


class TestPlainLines:
    def test_label_in_a_link_reads_the_following_markers(self):
        body = "[Native backup](https://x.example/a)\n\n✓\n\n✗\n\n[Next](/n)\n"

        assert read_row(body, "Native backup", ["A", "B"]).markers == (YES, NO)

    def test_following_image_markers(self):
        body = (
            "SQL Server 2025\n\n![Yes](/yes.png)\n\n![No](/none.png)\n\nNext feature\n"
        )

        reading = read_row(body, "SQL Server 2025", ["Professional", "Standard"])

        assert reading.markers == (YES, NO)

    def test_markers_on_the_label_line(self):
        # Review finding 1: the line was collapsed before splitting into cells.
        body = "Data compare  ✓  ✗\n"

        assert read_row(body, "Data compare", ["A", "B"]).markers == (YES, NO)

    def test_markers_separated_by_one_space_are_one_cell(self):
        body = "Data compare ✓ ✗\n"

        assert read_row(body, "Data compare", ["A", "B"]).markers == (OTHER, NO)

    def test_label_after_a_heading_or_list_prefix(self):
        body = "## Data compare\n\n✓\n"

        assert read_row(body, "Data compare", ["A"]).markers == (YES,)

    def test_label_must_start_the_line(self):
        body = "Fast Data compare\n\n✓\n"

        assert read_row(body, "Data compare", ["A"]).problem == "row not found"

    def test_the_first_row_in_the_body_wins_between_a_line_and_a_table(self):
        body = "Data compare\n\n✗\n\n| F | A |\n|---|---|\n| Data compare | ✓ |\n"

        assert read_row(body, "Data compare", ["A"]).markers == (NO,)

    def test_markers_on_the_label_line_then_on_the_following_lines(self):
        body = "Data compare ✓\n\n✗\n"

        assert read_row(body, "Data compare", ["A", "B"]).markers == (YES, NO)

    def test_markers_written_as_list_items(self):
        # Review finding 2: "- ✓" was not a marker, so reading stopped.
        body = "Data compare\n\n- ✓\n- ✗\n* ✓\n1. ✓\n"

        reading = read_row(body, "Data compare", ["A", "B", "C", "D"])

        assert reading.markers == (YES, NO, YES, YES)

    def test_a_dash_alone_is_a_no_marker_not_a_bullet(self):
        body = "Data compare\n\n-\n✓\n"

        assert read_row(body, "Data compare", ["A", "B"]).markers == (NO, YES)

    def test_reading_stops_at_a_line_that_is_not_a_marker(self):
        body = "Native backup\n\n✓\n\nNext feature\n\n✓\n"

        assert read_row(body, "Native backup", ["A", "B"]).markers == (YES, NO)


class TestMarker:
    @pytest.mark.parametrize(
        ("cell", "value"),
        [
            ("Yes", YES),
            ("✔", YES),
            ("x", YES),
            ("![\\Yes](/i/yes.png)", YES),
            ("![](/images/features/bullet_edition.png)", YES),
            ('<img alt="Yes" src="yes.png">', YES),
            ("No", NO),
            ("—", NO),
            ("![No](/i/none.png)", NO),
            ("", NO),
            ("Contact sales", OTHER),
        ],
    )
    def test_cell_markers(self, cell, value):
        assert marker(cell) == value

    @pytest.mark.parametrize(
        ("cell", "value"),
        [
            # Beyond the README's first list (decided in ticket 13), any case.
            ("☑", YES),
            ("✅", YES),
            ("Included", YES),
            ("TRUE", YES),
            ("✕", NO),
            ("❌", NO),
            ("False", NO),
            ("None", NO),
            ("\u2013", NO),
            ("NO", NO),
        ],
    )
    def test_extra_markers_in_any_case(self, cell, value):
        assert marker(cell) == value

    @pytest.mark.parametrize(
        "cell", ["Not included", "Yes, with add-on", "✓ ✓", "No ![Yes](/yes.png)"]
    )
    def test_a_marker_with_other_text_is_not_a_marker(self, cell):
        assert marker(cell) == OTHER

    @pytest.mark.parametrize(
        "cell",
        [
            # Review finding 3: "check" inside a negative name read as yes.
            "![](/i/unchecked.svg)",
            "![](/i/no-check.png)",
            "![](/i/uncheck.png)",
            "![](/i/cross-tick.png)",
        ],
    )
    def test_negative_image_names_are_not_yes(self, cell):
        assert marker(cell) == NO

    @pytest.mark.parametrize(
        "cell",
        ["![](/i/checkmark.svg)", "![](/i/tick_green.png)", "![](/i/check-yes.png)"],
    )
    def test_positive_image_names(self, cell):
        assert marker(cell) == YES
