from pathlib import Path

import pytest

from webharvest.harvest import HarvestRequest, InvalidRequestError


pytestmark = pytest.mark.unit

URL = "https://example.com/docs/intro"
OUT_DIR = Path("out")
"""Validation never touches the output directory."""


class TestValidation:
    @pytest.mark.parametrize(
        ("url", "problem"),
        [
            ("ftp://example.com/file", "not an http or https URL"),
            ("example.com/page", "not an http or https URL"),
            ("http://", "no host"),
            ("https:///path", "no host"),
            ("http://[::1/", "Invalid port"),
            # httpx takes it, but urllib's urlsplit, which robots.py uses, refuses it.
            ("https://[example.com/", "Invalid IPv6 URL"),
            ("http://example.com:99999/", "port 99999 out of range"),
            ("http://example.com:abc/", "Invalid port"),
            ("http://exa\tmple.com/", "non-printable"),
            ("http://example.com/\n", "non-printable"),
            # httpx's IDNA check raises idna's own error, not httpx.InvalidURL.
            ("http://xn--/", "Malformed A-label"),
        ],
    )
    def test_a_url_that_cannot_be_fetched_is_refused(self, url, problem):
        with pytest.raises(InvalidRequestError, match=problem) as error:
            HarvestRequest(urls=(URL, url), out_dir=OUT_DIR)

        assert repr(url) in str(error.value)

    def test_a_request_needs_a_url(self):
        with pytest.raises(InvalidRequestError, match="no URL"):
            HarvestRequest(urls=(), out_dir=OUT_DIR)


def test_images_are_not_downloaded_unless_asked():
    assert HarvestRequest(urls=(URL,), out_dir=OUT_DIR).download_images is False
