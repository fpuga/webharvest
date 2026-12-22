"""Run ``trafilatura.extract`` on one page: imported in-process, or run as a script.

As a script it runs in an isolated environment holding another trafilatura
version (``harvest_web.py`` used 2.3.1), so it imports only trafilatura and the
standard library. It reads ``{"html", "url", "options"}`` as JSON on stdin and
writes ``{"markdown", "version"}`` as JSON on stdout.
"""

import json
import sys

import trafilatura


def extract_markdown(html: str, url: str, options: dict[str, bool]) -> str:
    """Markdown with trafilatura's frontmatter, as its CLI prints it with these flags."""
    return (
        trafilatura.extract(
            html,
            url=url,
            output_format="markdown",
            with_metadata=True,
            include_formatting=options.get("formatting", False),
            include_links=options.get("links", False),
            include_images=options.get("images", False),
            favor_recall=options.get("recall", False),
        )
        or ""
    )


def main() -> None:
    job = json.load(sys.stdin)
    markdown = extract_markdown(job["html"], job["url"], job["options"])
    json.dump({"markdown": markdown, "version": trafilatura.__version__}, sys.stdout)


if __name__ == "__main__":
    main()
