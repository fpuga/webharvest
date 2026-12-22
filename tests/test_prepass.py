import pytest
from lxml import html as lxml_html

from tests.helpers import load_fixture
from webharvest.dom import Dom, parse
from webharvest.prepass import PREPASS_STEPS


pytestmark = pytest.mark.unit

PAGE_URL = "https://example.com/docs/guide.html"


def prepassed(html: str, url: str = PAGE_URL) -> Dom:
    """``PREPASS_STEPS`` run on ``html`` parsed as the page at ``url``."""
    dom = parse(html, url)
    for step in PREPASS_STEPS:
        step(dom)
    return dom


def body(fragment: str) -> lxml_html.HtmlElement:
    """Run the pre-pass on a fragment and return the body of the tree."""
    return prepassed(f"<!DOCTYPE html><html><body>{fragment}</body></html>").root.find(
        "body"
    )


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

    def test_the_label_takes_the_icons_place_after_a_sibling(self):
        result = text('<td><b>Diff</b> <svg aria-label="Yes"></svg> (beta)</td>')

        assert result == "Diff Yes (beta)"

    def test_an_empty_page_marked_as_an_image_is_kept(self):
        dom = prepassed('<html role="img" aria-label="Logo"><body></body></html>')

        assert dom.root.get("aria-label") == "Logo"

    def test_role_img_wrapping_an_image_is_kept(self):
        markup = '<figure role="img" aria-label="Diagram"><img src="/d.png" alt="D"></figure>'

        result = body(markup)

        assert result.find(".//img").get("src") == "https://example.com/d.png"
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

        assert img.get("src") == "https://example.com/i/bullet.png"

    def test_lazy_image_replaces_a_data_uri_placeholder(self):
        placeholder = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
        markup = f'<img src="{placeholder}" data-src="/i/diagram.png">'

        img = body(markup).find(".//img")

        assert img.get("src") == "https://example.com/i/diagram.png"

    def test_inline_data_uri_image_without_lazy_src_is_kept(self):
        inline = "data:image/png;base64,iVBORw0KGgo="

        img = body(f'<img src="{inline}" alt="chart">').find(".//img")

        assert img.get("src") == inline

    def test_real_src_is_kept(self):
        img = body('<img src="/i/a.png" data-src="/i/b.png">').find(".//img")

        assert img.get("src") == "https://example.com/i/a.png"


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

    def test_inline_visibility_hidden_without_text_is_kept(self):
        # A spacer or a slot for JS: nothing to show, so its style is left.
        result = body('<div style="visibility: hidden"><img src="/s.gif"></div>')

        assert result.find(".//div").get("style") == "visibility: hidden"

    def test_a_summary_outside_details_is_kept(self):
        result = body("<div><summary>Not a disclosure</summary></div>")

        assert result.find(".//summary") is not None


class TestLinks:
    def test_headerlink_is_removed(self):
        result = text('<h1 id="g">Guide <a class="headerlink" href="#g">¶</a></h1>')

        assert result.strip() == "Guide"

    def test_heading_self_anchor_is_removed(self):
        assert text('<h2 id="f">Features <a href="#f">#</a></h2>').strip() == "Features"

    def test_empty_permalink_anchor_is_removed(self):
        markup = '<th id="x">Title<div class="permalink"><a href="#x"></a></div></th>'

        assert body(markup).find(".//a") is None

    @pytest.mark.parametrize(
        "invisible",
        ["&#8203;", "&#8204;", "&#8205;", "&#8288;", "&#65279;", " &#8203; "],
    )
    def test_a_permalink_of_zero_width_characters_is_removed(self, invisible):
        markup = f'<h2 id="f">Features<a href="#f">{invisible}</a></h2>'

        assert body(markup).find(".//a") is None

    def test_docusaurus_permalinks_are_removed(self):
        html = load_fixture(
            "permalink-anchor-leak", "postgresai-docusaurus-headings.html"
        )

        headings = prepassed(html).root.findall(".//h2")

        assert [
            lxml_html.tostring(h, encoding="unicode").strip() for h in headings
        ] == [
            '<h2 class="anchor" id="problem-demonstration">Problem demonstration</h2>',
            '<h2 class="anchor" id="recommendations">Recommendations</h2>',
        ]

    def test_a_link_with_text_next_to_a_zero_width_character_is_kept(self):
        markup = '<h2 id="f">Features <a href="#new">&#8203;(new)</a></h2>'

        assert body(markup).find(".//a").text_content() == "\u200b(new)"

    def test_an_in_page_link_outside_headings_is_kept(self):
        link = body('<p>See <a href="#features">#</a></p>').find(".//a")

        assert link is not None


class TestHeadingsLinkedToThemselves:
    def test_the_link_goes_and_its_content_stays(self):
        html = load_fixture("heading-self-link", "planetscale-title-links.html")

        headings = prepassed(html).root.xpath("//h2 | //h3")

        assert [
            lxml_html.tostring(h, encoding="unicode").strip() for h in headings
        ] == [
            '<h2 id="getting-started-with-schemadiff">Getting started with <code>schemadiff</code></h2>',
            '<h3 id="describe-a-database">Describe a database</h3>',
        ]

    def test_a_marker_in_its_own_element_goes_with_the_link(self):
        html = load_fixture("heading-self-link", "bytebase-marker-inside-link.html")

        headings = prepassed(html).root.xpath("//h2 | //h3")

        assert [(h.text_content(), len(h)) for h in headings] == [
            ("State-based version control (declarative)", 0),
            ("Lack of system support", 0),
        ]

    def test_a_title_that_reads_like_a_marker_word_keeps_its_text(self):
        # "link" beside a title is an icon's name; alone, it is the title.
        assert text('<h3 id="link"><a href="#link">link</a></h3>') == "link"

    def test_a_permalink_beside_the_link_goes_first(self):
        markup = '<h2 id="f"><a href="#f">Features</a> <a href="#f">#</a></h2>'

        result = body(markup)

        assert result.find(".//a") is None
        assert result.text_content().strip() == "Features"

    @pytest.mark.parametrize(
        ("title", "text"),
        [
            ("What is new in C#", "What is new in C#"),
            ("Comments start with <code>#</code>", "Comments start with #"),
            ("Symbolic <span>link</span>", "Symbolic link"),
        ],
    )
    def test_a_marker_that_belongs_to_the_title_is_kept(self, title, text):
        result = body(f'<h2 id="f"><a href="#f">{title}</a></h2>')

        assert result.find(".//a") is None
        assert result.text_content() == text

    @pytest.mark.parametrize(
        "href", ["#other", "#", "/guide", "https://example.org/#f"]
    )
    def test_a_title_that_links_elsewhere_is_kept(self, href):
        markup = f'<h2 id="f"><a href="{href}">Features</a></h2><h2 id="other">O</h2>'

        assert body(markup).find(".//a").text_content() == "Features"

    @pytest.mark.parametrize(
        "markup",
        [
            '<section id="f"><h2><a href="#f">Features</a></h2></section>',
            '<h2><a id="f" href="#f">Features</a></h2>',
            '<h2><a name="f" href="#f">Features</a></h2>',
            '<h2 id="características"><a href="#caracter%C3%ADsticas">Features</a></h2>',
        ],
        ids=["section", "link id", "link name", "percent-encoded"],
    )
    def test_the_section_may_be_named_around_or_inside_the_heading(self, markup):
        result = body(markup)

        assert result.find(".//a[@href]") is None
        assert result.text_content() == "Features"

    def test_a_title_that_links_to_the_section_around_it_is_kept(self):
        # The section starts at another heading: this one links up to it.
        markup = (
            '<section id="top"><h2>Guide</h2>'
            '<h3><a href="#top">Back to the guide</a></h3></section>'
        )

        assert body(markup).find(".//a") is not None

    def test_a_fragment_no_id_can_hold_is_kept(self):
        # "%00" decodes to a character that lxml refuses in an XPath query.
        assert (
            body('<h2 id="f"><a href="#%00">Features</a></h2>').find(".//a") is not None
        )

    def test_a_link_with_part_of_the_title_is_kept(self):
        link = body('<h2 id="f">New <a href="#f">Features</a></h2>').find(".//a")

        assert link.text_content() == "Features"


class TestAbsoluteUrls:
    def test_in_page_link_becomes_absolute_on_the_page(self):
        link = body('<p>See <a href="#features">features</a></p>').find(".//a")

        assert link.get("href") == "https://example.com/docs/guide.html#features"

    @pytest.mark.parametrize(
        ("markup", "attribute", "absolute"),
        [
            (
                '<a href="setup.html">Setup</a>',
                "href",
                "https://example.com/docs/setup.html",
            ),
            ('<a href="/blog/">Blog</a>', "href", "https://example.com/blog/"),
            ('<img src="../i/e.gif" alt="e">', "src", "https://example.com/i/e.gif"),
            (
                '<a href="//cdn.example.org/x">x</a>',
                "href",
                "https://cdn.example.org/x",
            ),
            (
                '<iframe src="frame.html"></iframe>',
                "src",
                "https://example.com/docs/frame.html",
            ),
            (
                '<a href=" setup.html ">Setup</a>',
                "href",
                "https://example.com/docs/setup.html",
            ),
        ],
    )
    def test_relative_urls_resolve_against_the_page(self, markup, attribute, absolute):
        element = body(markup)[0]

        assert element.get(attribute) == absolute

    def test_urls_resolve_against_the_base_element(self):
        html = (
            '<html><head><base href="/v2/"></head>'
            '<body><a href="setup.html">S</a><img src="e.gif"></body></html>'
        )

        result = prepassed(html).root.find("body")

        assert [e.get("href") or e.get("src") for e in result] == [
            "https://example.com/v2/setup.html",
            "https://example.com/v2/e.gif",
        ]

    def test_an_in_page_link_stays_on_the_page_despite_a_base_element(self):
        # A browser would follow the <base> to "/#top", the site's home page:
        # the author meant this page (a single-page app often has <base href="/">).
        html = (
            '<html><head><base href="/"></head><body><a href="#top">T</a></body></html>'
        )

        result = prepassed(html).root.find(".//a")

        assert result.get("href") == f"{PAGE_URL}#top"

    def test_urls_on_an_archived_page_keep_the_archived_url(self):
        archived = (
            "https://web.archive.org/web/2022id_/https://www.apexsql.com/diff.aspx"
        )
        dom = prepassed('<img src="images/17.png">', archived)

        assert dom.root.find(".//img").get("src") == (
            "https://web.archive.org/web/2022id_/https://www.apexsql.com/images/17.png"
        )

    @pytest.mark.parametrize(
        "url",
        [
            "https://other.example.org/page",
            "data:image/png;base64,iVBORw0KGgo=",
            "mailto:docs@example.com",
            "javascript:void(0)",
            "http://[broken",
            "",
        ],
    )
    def test_absolute_and_non_resolvable_urls_are_kept(self, url):
        result = body(f'<a href="{url}">x</a><img src="{url}">')

        assert [result[0].get("href"), result[1].get("src")] == [url, url]


class TestText:
    def test_nbsp_becomes_a_space(self):
        result = text("<pre><code>&nbsp;&nbsp;return a</code></pre><p>a&nbsp;b</p>")

        assert "\xa0" not in result
        assert "  return a" in result

    def test_nbsp_in_attributes_is_kept(self):
        # Only the text a reader sees: attribute values are not text.
        image = body('<img src="/a.png" alt="a&nbsp;b">').find(".//img")

        assert image.get("alt") == "a\xa0b"


class TestEmptyInput:
    @pytest.mark.parametrize("html", ["", " \n\t"])
    def test_an_empty_page_stays_an_empty_document(self, html):
        # An AWS WAF 202 challenge may have an empty body.
        result = prepassed(html).root

        assert lxml_html.tostring(result) == b"<html><body></body></html>"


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
