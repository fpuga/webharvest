import pytest
from lxml import html as lxml_html

from tests.fakes import FakeImageSink
from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import parse
from webharvest.images import ImageSource, image_source, localise_images


pytestmark = pytest.mark.unit

URL = "https://example.com/post"
PNG = "https://example.com/i/a.png"
DATA = "data:image/png;base64,iVBORw0KGgo="


def main_content(html: str) -> tuple[lxml_html.HtmlElement, ...]:
    """The ``<main>`` elements of ``html``, as a main-content selection holds them."""
    return tuple(parse(html, URL).root.iter("main"))


def image_attributes(elements: tuple[lxml_html.HtmlElement, ...]) -> list[dict]:
    return [dict(image.attrib) for element in elements for image in element.iter("img")]


class TestLocaliseImages:
    def test_every_image_is_localised_in_document_order_numbered_from_1(
        self, fake_image_sink: FakeImageSink
    ):
        elements = main_content(
            f'<main><img src="{PNG}"><p><img src="{DATA}"></p></main>'
            '<aside><img src="https://example.com/ad.png"></aside>'
            '<main><img src="https://example.com/i/b.png"></main>'
        )
        for src in (PNG, DATA, "https://example.com/i/b.png"):
            fake_image_sink.localise_as(src, src)

        localise_images(elements, fake_image_sink)

        assert fake_image_sink.calls == [
            (PNG, 1),
            (DATA, 2),
            ("https://example.com/i/b.png", 3),
        ]

    def test_a_downloaded_image_points_to_its_copy_titled_with_its_url(
        self, fake_image_sink: FakeImageSink
    ):
        elements = main_content(f'<main><img src="{PNG}" alt="A"></main>')
        fake_image_sink.localise_as(PNG, "post.images/01-a.png")

        localise_images(elements, fake_image_sink)

        assert image_attributes(elements) == [
            {"src": "post.images/01-a.png", "alt": "A", "title": PNG}
        ]

    def test_a_saved_data_image_gets_no_title(self, fake_image_sink: FakeImageSink):
        elements = main_content(f'<main><img src="{DATA}" title="Chart"></main>')
        fake_image_sink.localise_as(DATA, "post.images/01-image.png")

        localise_images(elements, fake_image_sink)

        assert image_attributes(elements) == [
            {"src": "post.images/01-image.png", "title": "Chart"}
        ]

    def test_an_image_kept_as_it_is_is_unchanged(self, fake_image_sink: FakeImageSink):
        elements = main_content(f'<main><img src="{PNG}" title="A"></main>')
        fake_image_sink.localise_as(PNG, PNG)

        localise_images(elements, fake_image_sink)

        assert image_attributes(elements) == [{"src": PNG, "title": "A"}]

    def test_an_image_without_src_is_asked_for_an_empty_one_and_left_without(
        self, fake_image_sink: FakeImageSink
    ):
        elements = main_content('<main><img alt="Logo"></main>')
        fake_image_sink.localise_as("", "")

        localise_images(elements, fake_image_sink)

        assert fake_image_sink.calls == [("", 1)]
        assert image_attributes(elements) == [{"alt": "Logo"}]

    def test_nothing_to_report_when_every_image_is_localised(
        self, fake_image_sink: FakeImageSink
    ):
        fake_image_sink.localise_as(PNG, "post.images/01-a.png")

        assert (
            localise_images(
                main_content(f'<main><img src="{PNG}"></main>'), fake_image_sink
            )
            == ()
        )


class TestFailedImages:
    def test_a_failed_image_keeps_its_url_and_is_reported(
        self, fake_image_sink: FakeImageSink
    ):
        elements = main_content(f'<main><img src="{PNG}" alt="A"></main>')
        fake_image_sink.fail(PNG, "HTTP 404 (Not Found)")

        diagnostics = localise_images(elements, fake_image_sink)

        assert image_attributes(elements) == [{"src": PNG, "alt": "A"}]
        assert diagnostics == (
            Diagnostic(
                Code.IMAGE_DOWNLOAD_FAILED, "1 image not saved: HTTP 404 (Not Found)"
            ),
        )

    def test_failures_are_one_diagnostic_counting_images_by_reason(
        self, fake_image_sink: FakeImageSink
    ):
        elements = main_content(
            "<main>"
            '<img src="https://example.com/a.png"><img src="https://example.com/b.png">'
            f'<img src="{PNG}">'
            '<img src="https://gone.example/c.png">'
            "</main>"
        )
        fake_image_sink.fail("https://example.com/a.png", "HTTP 404 (Not Found)")
        fake_image_sink.fail("https://example.com/b.png", "HTTP 404 (Not Found)")
        fake_image_sink.localise_as(PNG, "post.images/03-a.png")
        fake_image_sink.fail("https://gone.example/c.png", "dns_error (no such host)")

        diagnostics = localise_images(elements, fake_image_sink)

        assert diagnostics == (
            Diagnostic(
                Code.IMAGE_DOWNLOAD_FAILED,
                "3 images not saved: 2 for HTTP 404 (Not Found); 1 for dns_error (no such host)",
            ),
        )

    def test_a_failed_data_image_keeps_its_header_without_its_blob(
        self, fake_image_sink: FakeImageSink
    ):
        broken = "data:image/png;base64,iVBOR!"
        elements = main_content(f'<main><img src="{broken}" alt="A"></main>')
        fake_image_sink.fail(broken, "invalid base64 in a data: URI")

        diagnostics = localise_images(elements, fake_image_sink)

        assert image_attributes(elements) == [
            {"src": "data:image/png;base64,", "alt": "A"}
        ]
        assert (
            diagnostics[0].detail == "1 image not saved: invalid base64 in a data: URI"
        )

    def test_a_failed_data_image_without_a_comma_is_kept_whole(
        self, fake_image_sink: FakeImageSink
    ):
        broken = "data:image/png;base64"
        elements = main_content(f'<main><img src="{broken}"></main>')
        fake_image_sink.fail(broken, "a data: URI without a comma")

        localise_images(elements, fake_image_sink)

        assert image_attributes(elements) == [{"src": broken}]

    def test_an_image_that_appears_twice_counts_once(
        self, fake_image_sink: FakeImageSink
    ):
        elements = main_content(f'<main><img src="{PNG}"><img src="{PNG}"></main>')
        fake_image_sink.fail(PNG, "HTTP 404 (Not Found)")

        (diagnostic,) = localise_images(elements, fake_image_sink)

        assert diagnostic.detail == "1 image not saved: HTTP 404 (Not Found)"


class TestImageSource:
    @pytest.mark.parametrize(
        ("src", "source"),
        [
            ("data:image/png;base64,AAAA", ImageSource.DATA),
            ("DATA:,x", ImageSource.DATA),
            ("http://example.com/a.png", ImageSource.WEB),
            ("HTTPS://example.com/a.png", ImageSource.WEB),
            ("http://[::1/a.png", ImageSource.WEB),
            ("", ImageSource.OTHER),
            ("a.png", ImageSource.OTHER),
            ("ftp://example.com/a.png", ImageSource.OTHER),
            ("blob:https://example.com/1", ImageSource.OTHER),
        ],
    )
    def test_is_read_from_the_scheme_in_any_case(self, src, source):
        assert image_source(src) is source
