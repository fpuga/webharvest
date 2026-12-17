import pytest

from tests.helpers import challenge_response, html_response, http_response
from webharvest.image_files import (
    ImageContent,
    check_image,
    decode_data_uri,
    image_file_name,
)
from webharvest.images import ImageDownloadError


pytestmark = pytest.mark.unit

PNG = b"\x89PNG\r\n\x1a\n"
"""The signature a PNG file starts with: enough bytes to stand for an image."""


class TestDecodeDataUri:
    @pytest.mark.parametrize(
        ("src", "image"),
        [
            ("data:image/png;base64,iVBORw0KGgo=", ImageContent(PNG, "image/png")),
            ("data:image/png;base64,iVBO Rw0K\nGgo", ImageContent(PNG, "image/png")),
            ("DATA:Image/GIF;BASE64,R0lG", ImageContent(b"GIF", "image/gif")),
            (
                "data:image/svg+xml,%3Csvg%2F%3E",
                ImageContent(b"<svg/>", "image/svg+xml"),
            ),
            ("data:,hello", ImageContent(b"hello", "text/plain")),
        ],
    )
    def test_decodes_as_a_browser_does(self, src, image):
        assert decode_data_uri(src) == image

    @pytest.mark.parametrize(
        ("src", "reason"),
        [
            ("data:image/png;base64", "a data: URI without a comma"),
            ("data:image/png;base64,iVBOR!", "invalid base64 in a data: URI"),
            ("data:image/png;base64,iVBORw0KG", "invalid base64 in a data: URI"),
        ],
    )
    def test_what_cannot_be_decoded_is_a_failure(self, src, reason):
        with pytest.raises(ImageDownloadError, match=f"^{reason}$"):
            decode_data_uri(src)


class TestCheckImage:
    @pytest.mark.parametrize(
        "media_type", ["image/png", "application/octet-stream", ""]
    )
    def test_a_response_that_is_not_html_holds_the_image(self, media_type):
        url = "https://example.com/a.png"

        check_image(http_response(url, PNG, headers={"content-type": media_type}))

    @pytest.mark.parametrize(
        ("answer", "reason"),
        [
            (lambda url: html_response(url, status=404), "HTTP 404 (Not Found)"),
            (
                lambda url: challenge_response(url, "cloudflare"),
                "challenge (Cloudflare (cf-mitigated: challenge))",
            ),
            (html_response, "text/html, not an image"),
        ],
    )
    def test_a_response_that_is_not_the_image_is_a_failure(self, answer, reason):
        with pytest.raises(ImageDownloadError) as raised:
            check_image(answer("https://example.com/a.png"))

        assert str(raised.value) == reason


class TestImageFileName:
    @pytest.mark.parametrize(
        ("src", "media_type", "name"),
        [
            ("https://example.com/i/a.png", "image/png", "01-a.png"),
            (
                "https://example.com/i/Data%20Types.PNG?v=2",
                "image/png",
                "01-Data-Types.PNG",
            ),
            ("https://example.com/logo?version=1", "image/svg+xml", "01-logo.svg"),
            ("https://example.com/logo", "", "01-logo"),
            ("https://example.com/", "image/gif", "01-image.gif"),
            ("https://example.com/i/caf%C3%A9.jpg", "image/jpeg", "01-caf.jpg"),
            ("https://example.com/i/x.php", "image/png", "01-x.php"),
            (
                "https://example.com/i/x." + "b" * 90,
                "image/png",
                "01-x." + "b" * 74 + ".png",
            ),
            (
                "https://example.com/i/" + "a" * 120 + ".png",
                "image/png",
                "01-" + "a" * 76 + ".png",
            ),
        ],
    )
    def test_a_web_image_is_named_by_its_basename(self, src, media_type, name):
        assert image_file_name(1, src, media_type) == name

    @pytest.mark.parametrize(
        ("media_type", "name"),
        [
            ("image/png", "01-image.png"),
            ("image/jpeg", "01-image.jpg"),
            ("text/plain", "01-image.txt"),
            ("image/x-unknown", "01-image"),
        ],
    )
    def test_a_data_image_is_named_image_with_its_types_extension(
        self, media_type, name
    ):
        src = f"data:{media_type};base64,AAEC"

        assert image_file_name(1, src, media_type) == name

    @pytest.mark.parametrize(
        ("media_type", "extension"),
        [
            ("image/x-icon", ".ico"),
            ("image/vnd.microsoft.icon", ".ico"),
            ("image/jpg", ".jpg"),
            ("image/pjpeg", ".jpg"),
            ("image/x-png", ".png"),
            ("image/apng", ".apng"),
            ("image/x-ms-bmp", ".bmp"),
            ("image/jxl", ".jxl"),
        ],
    )
    def test_image_types_python_does_not_list_get_their_extension(
        self, media_type, extension
    ):
        assert image_file_name(1, "data:,", media_type) == f"01-image{extension}"

    def test_the_position_has_at_least_two_digits(self):
        assert image_file_name(123, "https://example.com/a.png", "image/png") == (
            "123-a.png"
        )
