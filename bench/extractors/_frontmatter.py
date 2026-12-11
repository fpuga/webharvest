"""Split the YAML-like frontmatter some tools prepend to their Markdown."""

import re


FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
FIELD = re.compile(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$")


def split_frontmatter(markdown: str) -> tuple[dict[str, str], str]:
    """Return the top-level ``key: value`` fields and the body.

    Tools do not always emit valid YAML (trafilatura leaves colons unquoted), so
    each line is read as ``key: value``; nested or multi-line values are kept
    as their first line.
    """
    match = FRONTMATTER.match(markdown)
    if not match:
        return {}, markdown
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if field := FIELD.match(line):
            fields[field.group(1)] = field.group(2).strip().strip("'\"")
    return fields, markdown[match.end() :]
