"""Rust converters: htmd as a webharvest ``Converter`` (``bench/install.sh`` builds it)."""

from pathlib import Path

from bench.extractors._subprocess import SubprocessConverter


TOOLS_DIR = Path(__file__).resolve().parents[2] / ".cache" / "bench-tools"
HTMD = SubprocessConverter(
    tool="htmd-cli",
    arguments=("--ignored-tags", "head,script,style,noscript"),
    binary=TOOLS_DIR / "bin" / "htmd",
)
