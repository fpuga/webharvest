"""Capture full HTML snapshots of the benchmark corpus (see corpus/README.md).

Usage:
    uv run corpus/capture.py [CASE_ID ...] [--har] [--force]

It runs in the project's environment: it imports webharvest's browser headers,
and its own dependencies are webharvest's (Playwright included) and the `bench`
dependency group of pyproject.toml.

For each case in corpus/manifest.yaml (or only the given ids) this fetches the
case URL plus its `extra_urls` with a normal browser User-Agent, honouring
robots.txt and a per-host delay, and writes them under
corpus/snapshots/<case-id>/ (gitignored) together with meta.json: capture
date, HTTP status, final URL, redirect chain, selected response headers,
network error kind, and the closest Wayback Machine capture.

--har additionally records a HAR plus the rendered DOM with Playwright
driving the local Chrome (channel="chrome") for cases with `har: true`.

No challenge/captcha evasion: a 403/429/challenge response is saved as-is,
because that response *is* the expected diagnostic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import socket
import sys
import time
import urllib.robotparser
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
import yaml
from playwright.sync_api import Error, sync_playwright

# The corpus is captured as webharvest fetches and renders: a WAF answers by what
# it sees, and a render that never goes idle is taken as it is after a while.
from webharvest.chrome import RENDER_TIMEOUT_S, SETTLE_S, settled_dom
from webharvest.fetch import BROWSER_HEADERS, USER_AGENT


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "manifest.yaml"
SNAPSHOTS = ROOT / "snapshots"

PER_HOST_DELAY_S = 5.0
WAYBACK_DELAY_S = 2.0
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
KEPT_HEADERS = (
    "content-type",
    "content-length",
    "server",
    "cf-ray",
    "cf-mitigated",
    "x-amz-cf-id",
    "x-amzn-waf-action",
    "x-cache",
    "location",
    "retry-after",
    "content-security-policy",
    "last-modified",
)

_last_hit: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}


def _throttle(host: str, delay: float = PER_HOST_DELAY_S) -> None:
    wait = _last_hit.get(host, 0.0) + delay - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.monotonic()


def _robots_allows(client: httpx.Client, url: str) -> bool | None:
    """True/False from robots.txt; None when robots.txt itself is unreachable."""
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _robots:
        _throttle(parts.netloc)
        try:
            resp = client.get(f"{base}/robots.txt")
        except httpx.HTTPError:
            _robots[base] = None
        else:
            parser = urllib.robotparser.RobotFileParser()
            if resp.status_code >= 400:  # noqa: PLR2004  # no robots.txt = allow all
                parser.parse([])
            else:
                parser.parse(resp.text.splitlines())
            _robots[base] = parser
    parser = _robots[base]
    return None if parser is None else parser.can_fetch(USER_AGENT, url)


def _error_kind(exc: Exception) -> str:
    text = repr(exc)
    if isinstance(exc, httpx.ConnectTimeout):
        return "connect_timeout"
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    if isinstance(exc, httpx.ConnectError) and (
        "Name or service not known" in text
        or "nodename nor servname" in text
        or "Temporary failure in name resolution" in text
        or "No address associated" in text
    ):
        return "dns_error"
    if isinstance(exc, httpx.ConnectError):
        return "connect_error"
    return "network_error"


def _wayback(url: str, timestamp: str | None) -> dict | None:
    query = f"url={quote(url, safe='')}"
    if timestamp:
        query += f"&timestamp={timestamp}"
    _throttle("archive.org", WAYBACK_DELAY_S)
    try:
        resp = httpx.get(
            f"https://archive.org/wayback/available?{query}", timeout=TIMEOUT
        )
        closest = resp.json().get("archived_snapshots", {}).get("closest")
    except httpx.HTTPError, ValueError:
        return None
    if not closest:
        return None
    return {
        "url": closest["url"].replace("http://", "https://", 1),
        "timestamp": closest["timestamp"],
        "status": closest.get("status"),
    }


def _wayback_timestamp(case: dict) -> str | None:
    """``YYYYMMDD`` of the case's incident, or None (closest capture to now)."""
    date = case.get("incident", {}).get("date")
    return str(date).replace("-", "") if date else None


def _slug(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:12]


def capture_url(
    client: httpx.Client, url: str, target: Path, wayback_ts: str | None
) -> dict:
    meta: dict = {
        "requested_url": url,
        "captured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "user_agent": USER_AGENT,
    }
    allowed = _robots_allows(client, url)
    meta["robots_allowed"] = allowed
    if allowed is False:
        meta["error_kind"] = "robots_disallowed"
    else:
        _throttle(urlsplit(url).netloc)
        try:
            resp = client.get(url)
        except httpx.HTTPError as exc:
            meta["error_kind"] = _error_kind(exc)
            meta["error"] = repr(exc)
        else:
            meta["status"] = resp.status_code
            meta["final_url"] = str(resp.url)
            meta["redirects"] = [[r.status_code, str(r.url)] for r in resp.history]
            meta["headers"] = {
                k: resp.headers[k] for k in KEPT_HEADERS if k in resp.headers
            }
            meta["bytes"] = len(resp.content)
            meta["sha256"] = hashlib.sha256(resp.content).hexdigest()
            meta["file"] = target.name
            target.write_bytes(resp.content)
    if not urlsplit(url).netloc.endswith("archive.org"):
        meta["wayback"] = _wayback(url, wayback_ts)
    return meta


def capture_har(url: str, dest: Path) -> dict:
    har = dest / "page.har"
    meta: dict = {"captured_at": datetime.now(UTC).isoformat(timespec="seconds")}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(
            user_agent=USER_AGENT,
            extra_http_headers={"Accept-Language": BROWSER_HEADERS["Accept-Language"]},
            record_har_path=str(har),
            record_har_content="embed",
        )
        page = context.new_page()
        started = time.monotonic()
        try:
            resp = page.goto(url, wait_until="load", timeout=RENDER_TIMEOUT_S * 1000)
            meta["status"] = resp.status if resp else None
            meta["final_url"] = page.url
            remaining = RENDER_TIMEOUT_S - (time.monotonic() - started)
            html, meta["wait_condition"] = settled_dom(
                page, settle=SETTLE_S, remaining=remaining
            )
            (dest / "rendered.html").write_text(html, encoding="utf-8")
            meta["rendered_file"] = "rendered.html"
        except Error as exc:
            meta["error"] = str(exc).splitlines()[0]
        context.close()
        browser.close()
    meta["har_file"] = har.name
    return meta


def main() -> int:
    args = _parser().parse_args()
    cases = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["cases"]
    if args.ids:
        unknown = set(args.ids) - {c["id"] for c in cases}
        if unknown:
            sys.stderr.write(f"unknown case ids: {sorted(unknown)}\n")
            return 2
        cases = [c for c in cases if c["id"] in args.ids]

    socket.setdefaulttimeout(30)
    with httpx.Client(
        headers=BROWSER_HEADERS, follow_redirects=True, timeout=TIMEOUT
    ) as client:
        for case in cases:
            _capture_case(client, case, force=args.force, har=args.har)
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("ids", nargs="*", help="case ids to capture (default: all)")
    ap.add_argument(
        "--har",
        action="store_true",
        help="also record HAR + rendered DOM for har: true cases",
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help="recapture cases that already have a snapshot",
    )
    return ap


def _capture_case(client: httpx.Client, case: dict, *, force: bool, har: bool) -> None:
    dest = SNAPSHOTS / case["id"]
    meta_path = dest / "meta.json"
    if meta_path.exists() and not force and not har:
        sys.stdout.write(f"[keep] {case['id']}\n")
        return
    dest.mkdir(parents=True, exist_ok=True)
    wayback_ts = _wayback_timestamp(case)
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    if force or "page" not in meta:
        meta["page"] = capture_url(client, case["url"], dest / "page.html", wayback_ts)
        meta["extra"] = [
            capture_url(client, extra, dest / f"extra-{_slug(extra)}.html", wayback_ts)
            for extra in case.get("extra_urls", [])
        ]
    if har and case.get("har"):
        meta["har"] = capture_har(case["url"], dest)
    meta_path.write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    page = meta["page"]
    status = page.get("status", page.get("error_kind"))
    sys.stdout.write(f"[{status}] {case['id']} {page.get('final_url', case['url'])}\n")


if __name__ == "__main__":
    sys.exit(main())
