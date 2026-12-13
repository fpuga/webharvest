"""Rust converters: a selector scope converted by htmd (``bench/install.sh`` builds it)."""

from dataclasses import dataclass
from pathlib import Path

from bench.extractors._subprocess import run_tool
from bench.model import Extraction, Page
from bench.scope import DESCRIPTION, scope


TOOLS_DIR = Path(__file__).resolve().parents[2] / ".cache" / "bench-tools"
HTMD = TOOLS_DIR / "bin" / "htmd"


@dataclass(frozen=True)
class ScopeHtmd:
    name: str = "scope-htmd"
    family: str = "boundary+converter"
    command: str = f"{DESCRIPTION} → htmd --ignored-tags head,script,style,noscript"

    def version(self) -> str:
        return f"htmd-cli {run_tool([HTMD, '--version'], '').split()[-1]}"

    def extract(self, page: Page) -> Extraction:
        markdown = run_tool(
            [HTMD, "--ignored-tags", "head,script,style,noscript"], scope(page.html)
        )
        return Extraction(markdown=markdown)
