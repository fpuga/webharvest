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

    @pytest.mark.parametrize(
        ("markup", "marker"),
        [
            ('<span class="icon--tick"></span>', "✓"),
            ('<span class="icon icon-check"></span>', "✓"),
            ('<span class="icon--minus color--grey--6"></span>', "✗"),
            ('<span class="icon--cross"></span>', "✗"),
        ],
    )
    def test_empty_icon_class_becomes_a_marker(self, markup, marker):
        assert text(f"<table><tr><td>{markup}</td></tr></table>") == marker

    def test_checked_cell_gets_a_marker(self):
        assert text('<table><tr><td class="checked"></td></tr></table>') == "✓"

    def test_bem_element_name_is_not_a_marker(self):
        # Redgate: the cell class names the column, the icon inside is the marker.
        markup = '<table><tr><td class="feature-table__check"></td></tr></table>'

        assert text(markup) == ""

    def test_elements_with_text_keep_it(self):
        assert text('<p class="no-js">Plain text</p>') == "Plain text"


class TestImages:
    def test_lazy_image_gets_its_src(self):
        img = body('<img class="lazyload" data-src="/i/bullet.png">').find(".//img")

        assert img.get("src") == "/i/bullet.png"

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

    def test_doctype_is_kept(self):
        assert prepass(
            "<!DOCTYPE html><html><body><p>x</p></body></html>", PAGE_URL
        ).startswith("<!DOCTYPE html>")
