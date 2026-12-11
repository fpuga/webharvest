import pytest
from lxml import html as lxml_html

from bench.prepass import prepass


pytestmark = pytest.mark.unit

PAGE_URL = "https://example.com/docs/guide.html"


def body(fragment: str) -> lxml_html.HtmlElement:
    """Run the pre-pass on a fragment and return the parsed body of the result."""
    out = prepass(f"<!DOCTYPE html><html><body>{fragment}</body></html>", PAGE_URL)
    return lxml_html.document_fromstring(out).find("body")


def text(fragment: str) -> str:
    return body(fragment).text_content()


class TestIconsToText:
    def test_svg_aria_label_becomes_text(self):
        result = text('<td><svg aria-label="Yes"><path d="M1"/></svg></td>')

        assert result == "Yes"

    def test_svg_title_becomes_text(self):
        assert text("<td><svg><title>Included</title><path/></svg></td>") == "Included"

    def test_role_img_aria_label_becomes_text(self):
        assert text('<td><i role="img" aria-label="No"></i></td>') == "No"

    def test_role_img_wrapping_an_image_is_kept(self):
        markup = '<figure role="img" aria-label="Diagram"><img src="/d.png" alt="D"></figure>'

        result = body(markup)

        assert result.find(".//img").get("src") == "/d.png"
        assert "Diagram" not in result.text_content()

    def test_role_img_with_text_is_kept(self):
        markup = '<div role="img" aria-label="Rating">4 of 5 stars</div>'

        assert text(markup) == "4 of 5 stars"

    @pytest.mark.parametrize(
        ("markup", "marker"),
        [
            ('<span class="icon--tick"></span>', "✓"),
            ('<span class="icon icon-check"></span>', "✓"),
            ('<span class="icon--minus color--grey--6"></span>', "✗"),
            ('<span class="icon--cross"></span>', "✗"),
            ('<i class="fa fa-check-circle"></i>', "✓"),
            ('<i class="fa-solid fa-circle-xmark"></i>', "✗"),
            ('<i class="icon icon-no-check"></i>', "✗"),
        ],
    )
    def test_empty_icon_class_becomes_a_marker(self, markup, marker):
        assert text(f"<table><tr><td>{markup}</td></tr></table>") == marker

    @pytest.mark.parametrize(
        ("cell", "marker"),
        [('<td class="checked"></td>', "✓"), ('<td class="cell unchecked"></td>', "✗")],
    )
    def test_marker_cell_class_gets_a_marker(self, cell, marker):
        assert text(f"<table><tr>{cell}</tr></table>") == marker

    def test_bem_element_name_is_not_a_marker(self):
        # Redgate: the cell class names the column, the icon inside is the marker.
        markup = '<table><tr><td class="feature-table__check"></td></tr></table>'

        assert text(markup) == ""

    @pytest.mark.parametrize(
        "markup",
        [
            '<span class="no-print"></span>',
            '<span class="check-in"></span>',
            '<i class="tick-label"></i>',
            '<span class="icon-wrapper no"></span>',
            # Devart ordering: a quantity control, not a cell marker.
            '<button><span class="icon icon-minus-dark"></span></button>',
        ],
    )
    def test_other_empty_classes_are_not_markers(self, markup):
        assert text(f"<table><tr><td>{markup}</td></tr></table>") == ""

    def test_utility_cell_class_is_not_a_marker(self):
        assert text('<table><tr><td class="no-border"></td></tr></table>') == ""

    def test_elements_with_text_keep_it(self):
        assert text('<p class="no-js">Plain text</p>') == "Plain text"


class TestImages:
    def test_lazy_image_gets_its_src(self):
        img = body('<img class="lazyload" data-src="/i/bullet.png">').find(".//img")

        assert img.get("src") == "/i/bullet.png"

    def test_lazy_image_replaces_a_data_uri_placeholder(self):
        placeholder = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
        markup = f'<img src="{placeholder}" data-src="/i/diagram.png">'

        img = body(markup).find(".//img")

        assert img.get("src") == "/i/diagram.png"

    def test_inline_data_uri_image_without_lazy_src_is_kept(self):
        inline = "data:image/png;base64,iVBORw0KGgo="

        img = body(f'<img src="{inline}" alt="chart">').find(".//img")

        assert img.get("src") == inline

    def test_real_src_is_kept(self):
        img = body('<img src="/i/a.png" data-src="/i/b.png">').find(".//img")

        assert img.get("src") == "/i/a.png"


class TestHiddenContent:
    def test_details_are_unwrapped(self):
        result = body("<details><summary>More</summary><p>HIDDEN</p></details>")

        assert result.find(".//details") is None
        assert "HIDDEN" in result.text_content()
        assert "More" in result.text_content()

    def test_hidden_attribute_is_removed(self):
        result = body('<div role="tabpanel" hidden>PANEL</div>')

        assert result.find(".//div").get("hidden") is None

    def test_inline_visibility_hidden_is_removed_from_text(self):
        result = body('<div style="visibility: hidden; position: absolute">TOPIC</div>')

        assert result.find(".//div").get("style") == "position: absolute"

    def test_display_none_is_kept(self):
        result = body('<div style="display:none">MENU</div>')

        assert result.find(".//div").get("style") == "display:none"


class TestLinks:
    def test_headerlink_is_removed(self):
        result = text('<h1 id="g">Guide <a class="headerlink" href="#g">¶</a></h1>')

        assert result.strip() == "Guide"

    def test_heading_self_anchor_is_removed(self):
        assert text('<h2 id="f">Features <a href="#f">#</a></h2>').strip() == "Features"

    def test_empty_permalink_anchor_is_removed(self):
        markup = '<th id="x">Title<div class="permalink"><a href="#x"></a></div></th>'

        assert body(markup).find(".//a") is None

    def test_in_page_link_becomes_absolute_on_the_page(self):
        link = body('<p>See <a href="#features">features</a></p>').find(".//a")

        assert link.get("href") == "https://example.com/docs/guide.html#features"


class TestText:
    def test_nbsp_becomes_a_space(self):
        result = text("<pre><code>&nbsp;&nbsp;return a</code></pre><p>a&nbsp;b</p>")

        assert "\xa0" not in result
        assert "  return a" in result

    @pytest.mark.parametrize(
        "doctype",
        [
            "<!DOCTYPE html>",
            (
                '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" '
                '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">'
            ),
        ],
    )
    def test_doctype_is_kept(self, doctype):
        result = prepass(f"{doctype}<html><body><p>x</p></body></html>", PAGE_URL)

        assert result.startswith(doctype)

    def test_doctype_after_a_byte_order_mark_is_kept(self):
        result = prepass("﻿<!DOCTYPE html><html><body>x</body></html>", PAGE_URL)

        assert result.startswith("<!DOCTYPE html>")

    def test_no_doctype_is_added(self):
        result = prepass("<html><body><p>x</p></body></html>", PAGE_URL)

        assert result.startswith("<html>")


class TestEmptyInput:
    @pytest.mark.parametrize("html", ["", " \n\t"])
    def test_empty_page_is_returned_unchanged(self, html):
        # An AWS WAF 202 challenge may have an empty body.
        assert prepass(html, PAGE_URL) == html


class TestSmokeFixture:
    """The support matrix of research 02's synthetic smoke fixture.

    `.scratch/harvester-v2/research/assets/02-smoke-fixture.html`: one marker
    per cell, in four encodings. The pre-pass gives every cell text, and leaves
    the image alt, which extractors already read, as it is.
    """

    MATRIX = (
        "<table>"
        "<thead><tr><th>Engine</th><th>Diff</th><th>Apply</th><th>Lint</th><th>Drift</th></tr></thead>"
        "<tbody>"
        '<tr><td>PostgreSQL</td><td><svg class="icon" aria-label="Yes" viewBox="0 0 10 10"><path d="M1 5l3 3 5-7"/></svg></td>'
        '<td><img src="/img/check.svg" alt="Yes"></td><td><span class="icon--tick"></span></td><td class="checked"></td></tr>'
        '<tr><td>MySQL</td><td>✓</td><td><img src="/img/cross.svg" alt="No"></td>'
        '<td><span class="icon--cross"></span></td><td class="unchecked"></td></tr>'
        "</tbody></table>"
    )

    def cells(self, row: int) -> list[str]:
        rows = body(self.MATRIX).findall(".//tbody/tr")
        return [cell.text_content() for cell in rows[row]]

    def alts(self, row: int) -> list[str]:
        rows = body(self.MATRIX).findall(".//tbody/tr")
        return [image.get("alt") for image in rows[row].iter("img")]

    def test_yes_row_has_a_marker_in_every_cell(self):
        assert self.cells(0) == ["PostgreSQL", "Yes", "", "✓", "✓"]
        assert self.alts(0) == ["Yes"]

    def test_no_row_keeps_its_text_and_alt_and_gets_crosses(self):
        assert self.cells(1) == ["MySQL", "✓", "", "✗", "✗"]
        assert self.alts(1) == ["No"]
