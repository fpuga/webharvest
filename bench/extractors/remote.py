"""Remote ceiling services, on live URLs only (``bench run --live``).

A comparison for the local configs, never part of the CLI. Jina Reader is used
keyless, which allows 20 requests a minute.
"""

import time
from dataclasses import dataclass, field

import httpx

from bench.model import Extraction, ExtractorError


JINA_READER = "https://r.jina.ai/"
CONTENT_MARKER = "Markdown Content:\n"
TIMEOUT = httpx.Timeout(90.0, connect=15.0)


@dataclass
class JinaReader:
    """Jina Reader with its default engine and no generated alt text."""

    delay_s: float = 4.0
    """Seconds between requests: keyless use allows 20 a minute."""
    name: str = "jina-reader"
    _last_request: float = field(default=0.0, repr=False)

    def extract_live(self, client: httpx.Client, url: str) -> Extraction:
        wait = self._last_request + self.delay_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
        try:
            response = client.get(JINA_READER + url, timeout=TIMEOUT)
        except httpx.HTTPError as error:
            raise ExtractorError(f"{type(error).__name__}: {error}") from None
        if response.status_code != httpx.codes.OK:
            raise ExtractorError(f"HTTP {response.status_code}")
        return _parse(response.text)


def _parse(text: str) -> Extraction:
    """Split Jina's ``Key: value`` header lines from the Markdown body."""
    header, marker, body = text.partition(CONTENT_MARKER)
    if not marker:
        return Extraction(markdown=text)
    fields = dict(line.split(": ", 1) for line in header.splitlines() if ": " in line)
    metadata = {"date_published": fields.get("Published Time", "")}
    return Extraction(markdown=body, metadata=metadata)
