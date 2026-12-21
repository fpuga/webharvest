from dataclasses import dataclass, replace

import pytest

from bench.extractors.derived import BodyPlusMetadata
from bench.extractors.pipeline import (
    ExtractorSubject,
    KeepSources,
    Prepassed,
    prepass_html,
    with_prepass,
)
from bench.model import ExtractorError, Page
from webharvest.convert import ConversionError
from webharvest.dom import Dom
from webharvest.extract import DEFAULT_EXTRACTOR
from webharvest.prepass import PREPASS_STEPS


pytestmark = pytest.mark.unit

PAGE = Page("case", "https://example.com/post", "<main><p>Text</p></main>")


@dataclass(frozen=True)
class FailingConverter:
    """A ``Converter`` whose label and conversion both fail."""

    @property
    def label(self) -> str:
        raise ConversionError("tool not found: run bench/install.sh")

    def convert(self, html: str) -> str:  # noqa: ARG002  (the Converter signature)
        raise ConversionError("tool: exit 1: boom")


def drop_scripts(dom: Dom) -> None: ...


def trim(markdown: str) -> str:
    return markdown.strip()


class TestCommand:
    def test_names_every_stage_in_order(self, fake_converter):
        extractor = replace(
            DEFAULT_EXTRACTOR,
            prepass=(drop_scripts,),
            converter=fake_converter,
            postprocess=(trim,),
        )

        command = ExtractorSubject("x", extractor).command

        assert command == (
            f"webharvest: drop_scripts → {extractor.main_content!r}"
            f" → {extractor.converter!r} → trim → {extractor.loss!r}"
        )


class TestMetadata:
    PAGE = Page(
        "case",
        "https://example.com/post",
        '<html><head><meta name="author" content="Ada"></head>'
        '<body><main><time datetime="2023-12-18T09:00:00.000Z">x</time></main>'
        "</body></html>",
    )

    def test_a_subject_reports_the_pipelines_metadata_when_asked(self):
        subject = ExtractorSubject("x", DEFAULT_EXTRACTOR, metadata=True)

        assert subject.extract(self.PAGE).metadata == {
            "title": "",
            "author": "Ada",
            "date_published": "2023-12-18T09:00:00Z",
            "date_modified": "",
        }

    def test_by_default_it_reports_no_metadata(self):
        subject = ExtractorSubject("x", DEFAULT_EXTRACTOR)

        assert subject.extract(self.PAGE).metadata is None

    def test_its_command_names_the_reader_first(self):
        subject = ExtractorSubject("x", DEFAULT_EXTRACTOR, metadata=True)

        assert subject.command.startswith("webharvest: read_metadata → ")


class TestReported:
    def test_a_subject_records_what_the_pipeline_reported(self):
        page = Page(
            "case",
            "https://example.com/post",
            "<main><ul><li>Alpha</li><li>Bravo</li><li>Charlie</li></ul></main>",
        )
        drop_bullets = replace(
            DEFAULT_EXTRACTOR, postprocess=(lambda md: md.replace("* ", ""),)
        )

        extraction = ExtractorSubject("x", drop_bullets).extract(page)

        assert extraction.pipeline_diagnostics == ("suspected_loss: li 3→0",)

    def test_nothing_reported_is_recorded_as_such(self):
        assert (
            ExtractorSubject("x", DEFAULT_EXTRACTOR).extract(PAGE).pipeline_diagnostics
            == ()
        )

    def test_what_it_reports_is_not_scored_as_diagnostics(self):
        assert (
            ExtractorSubject("x", DEFAULT_EXTRACTOR).extract(PAGE).diagnostics is None
        )


class TestImages:
    @pytest.mark.parametrize(
        "src", ["https://example.com/i/a.png", "data:image/png;base64,iVBORw0KGgo="]
    )
    def test_keep_sources_keeps_every_image_as_it_is(self, src):
        assert KeepSources().localise(src, 1) == src

    def test_a_subject_keeps_the_pages_images_in_its_markdown(self):
        page = Page(
            "case",
            "https://example.com/post",
            '<main><p><img src="/a.png" alt="A"></p>'
            '<p><img src="data:image/gif;base64,R0lG" alt="B"></p></main>',
        )

        markdown = ExtractorSubject("x", DEFAULT_EXTRACTOR).extract(page).markdown

        assert markdown == (
            "![A](https://example.com/a.png)\n\n![B](data:image/gif;base64,R0lG)\n"
        )


class TestErrors:
    def test_an_unreadable_converter_version_is_an_extractor_error(self):
        subject = ExtractorSubject(
            "x", replace(DEFAULT_EXTRACTOR, converter=FailingConverter())
        )

        with pytest.raises(ExtractorError, match="tool not found"):
            subject.version()

    def test_a_conversion_error_is_an_extractor_error(self):
        subject = ExtractorSubject(
            "x", replace(DEFAULT_EXTRACTOR, converter=FailingConverter())
        )

        with pytest.raises(ExtractorError, match=r"^tool: exit 1: boom$"):
            subject.extract(PAGE)


class TestPrepassHtml:
    def test_runs_webharvests_pre_pass_on_the_page(self):
        html = '<html><body><a href="#f">F</a><span class="icon--tick"></span></body></html>'

        result = prepass_html(html, PAGE.url)

        assert result == (
            '<html><body><a href="https://example.com/post#f">F</a>'
            '<span class="icon--tick">✓</span></body></html>'
        )

    @pytest.mark.parametrize(
        "doctype",
        [
            "<!DOCTYPE html>",
            (
                '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" '
                '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">'
            ),
        ],
    )
    def test_doctype_is_kept(self, doctype):
        result = prepass_html(f"{doctype}<html><body><p>x</p></body></html>", PAGE.url)

        assert result.startswith(doctype)

    def test_doctype_after_a_byte_order_mark_is_kept(self):
        result = prepass_html(
            "\ufeff<!DOCTYPE html><html><body>x</body></html>", PAGE.url
        )

        assert result.startswith("<!DOCTYPE html>")

    def test_no_doctype_is_added(self):
        result = prepass_html("<html><body><p>x</p></body></html>", PAGE.url)

        assert result.startswith("<html>")

    @pytest.mark.parametrize("html", ["", " \n\t"])
    def test_an_empty_page_becomes_an_empty_document(self, html):
        # An AWS WAF 202 challenge may have an empty body: webharvest sees the same.
        assert prepass_html(html, PAGE.url) == "<html><body></body></html>"


class TestWithPrepass:
    def test_a_pipeline_gets_the_pre_pass_as_its_own_stages(self):
        subject = ExtractorSubject("x", replace(DEFAULT_EXTRACTOR, prepass=()))

        measured = with_prepass(subject)

        assert measured == ExtractorSubject("x", DEFAULT_EXTRACTOR)
        assert measured.extractor.prepass == PREPASS_STEPS

    def test_any_other_subject_reads_the_pre_passed_html(self, echo_subject):
        page = Page("case", PAGE.url, '<p><a href="#f">F</a></p>')

        extraction = with_prepass(echo_subject).extract(page)

        assert extraction.markdown == prepass_html(page.html, page.url)

    def test_the_wrapper_keeps_the_subjects_description(self, echo_subject):
        measured = with_prepass(echo_subject)

        assert isinstance(measured, Prepassed)
        assert (measured.name, measured.family, measured.version()) == (
            "echo",
            "full-page",
            "1",
        )

    def test_the_wrappers_command_lists_the_pre_pass_steps_as_a_pipeline_does(
        self, echo_subject
    ):
        pipeline = with_prepass(
            ExtractorSubject("x", replace(DEFAULT_EXTRACTOR, prepass=()))
        )

        command = with_prepass(echo_subject).command

        steps = " → ".join(step.__qualname__ for step in PREPASS_STEPS)
        assert command == f"webharvest pre-pass: {steps}; then echo"
        assert pipeline.command.startswith(f"webharvest: {steps} → ")

    def test_a_derived_row_gets_the_pre_pass_on_its_body_only(self, echo_subject):
        pipeline = ExtractorSubject("x", replace(DEFAULT_EXTRACTOR, prepass=()))

        measured = with_prepass(BodyPlusMetadata(body=pipeline))

        assert measured == BodyPlusMetadata(body=with_prepass(pipeline))
        assert with_prepass(BodyPlusMetadata(body=echo_subject)) == (
            BodyPlusMetadata(body=Prepassed(echo_subject))
        )
