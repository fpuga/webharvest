import os
import stat
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from webharvest.frontmatter import Frontmatter
from webharvest.manifest import Manifest, Origin, Outcome, PageRecord, RunInfo
from webharvest.metadata import Metadata
from webharvest.output import OutputDir, OutputDirError


pytestmark = pytest.mark.integration

URL = "https://example.com/post"
RUN = RunInfo("0.1.0", "page", datetime(2026, 12, 16, tzinfo=UTC))
PAGE = PageRecord(
    url=URL,
    final_url=URL,
    origin=Origin.REQUESTED,
    outcome=Outcome.HARVESTED,
    http_status=200,
    file=None,
    diagnostics=(),
)
FRONTMATTER = Frontmatter(
    page=PAGE,
    fetched_at=datetime(2026, 12, 16, 9, 30, 5, 123, tzinfo=UTC),
    metadata=Metadata(),
    extractor="main(main)+markdownify 1.2.4",
    webharvest_version="0.1.0",
)


def written(path: Path, frontmatter: Frontmatter, markdown: str = "# Post") -> str:
    name = OutputDir(path).write_page(frontmatter, markdown)
    return (path / name).read_text(encoding="utf-8")


class TestWritePage:
    def test_the_markdown_ends_with_one_newline(self, tmp_path):
        assert written(tmp_path, FRONTMATTER, "\n# Post\n\n\n").endswith(
            "---\n\n# Post\n"
        )

    def test_a_directory_that_cannot_be_written_is_an_output_error(self, tmp_path):
        out = OutputDir(tmp_path / "out")
        out.path.chmod(0o500)
        try:
            with pytest.raises(OutputDirError, match="cannot write"):
                out.write_page(FRONTMATTER, "# Post")
        finally:
            out.path.chmod(0o700)


class TestFiles:
    @pytest.fixture
    def umask_022(self) -> Iterator[None]:
        previous = os.umask(0o022)
        try:
            yield
        finally:
            os.umask(previous)

    @pytest.mark.usefixtures("umask_022")
    def test_files_get_the_permissions_of_the_umask(self, tmp_path):
        out = OutputDir(tmp_path)
        name = out.write_page(FRONTMATTER, "# Post")
        out.write_manifest(Manifest((), RUN))

        modes = {
            path.name: stat.S_IMODE(path.stat().st_mode) for path in tmp_path.iterdir()
        }

        assert modes == {name: 0o644, "manifest.json": 0o644}

    def test_an_interrupted_write_leaves_no_temporary_file(self, tmp_path, monkeypatch):
        out = OutputDir(tmp_path)

        def interrupted(*_args: object) -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr(Path, "replace", interrupted)
        with pytest.raises(KeyboardInterrupt):
            out.write_manifest(Manifest((), RUN))

        assert list(tmp_path.iterdir()) == []
