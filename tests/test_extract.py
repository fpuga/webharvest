from dataclasses import replace
from importlib.metadata import version

import pytest

from webharvest.convert import Converter
from webharvest.diagnostics import Code
from webharvest.dom import Dom, parse
from webharvest.extract import DEFAULT_EXTRACTOR, Extractor, MarkdownStep
from webharvest.main_content import DEFAULT_MAIN_CONTENT, MainContent
from webharvest.prepass import DomStep


pytestmark = pytest.mark.unit

URL = "https://example.com/post"
MARKDOWNIFY = f"markdownify {version('markdownify')}"
PAGE = "<html><body><nav>Menu</nav><main><h1>Title</h1></main></body></html>"


def extractor(
    converter: Converter,
    *,
    prepass: tuple[DomStep, ...] = (),
    postprocess: tuple[MarkdownStep, ...] = (),
) -> Extractor:
    return Extractor(
        prepass=prepass,
        main_content=DEFAULT_MAIN_CONTENT,
        converter=converter,
        postprocess=postprocess,
    )


class TestExtract:
    def test_the_converter_gets_the_main_content_html(self, fake_converter):
        extractor(fake_converter).extract(parse(PAGE, URL))

        assert fake_converter.calls == ["<main><h1>Title</h1></main>"]

    def test_the_markdown_is_the_converters(self, fake_converter):
        fake_converter.markdown = "# Title"

        extraction = extractor(fake_converter).extract(parse(PAGE, URL))

        assert extraction.markdown == "# Title"

    def test_the_pre_pass_steps_change_the_tree_in_order_first(self, fake_converter):
        def rename(dom: Dom) -> None:
            dom.root.find(".//h1").text = "Renamed"

        def shout(dom: Dom) -> None:
            heading = dom.root.find(".//h1")
            heading.text = heading.text.upper()

        extractor(fake_converter, prepass=(rename, shout)).extract(parse(PAGE, URL))

        assert fake_converter.calls == ["<main><h1>RENAMED</h1></main>"]

    def test_the_post_processing_steps_run_in_order_last(self, fake_converter):
        fake_converter.markdown = "# Title"
        steps = (lambda md: md + "\n\nend", lambda md: md.replace("end", "END"))

        extraction = extractor(fake_converter, postprocess=steps).extract(
            parse(PAGE, URL)
        )

        assert extraction.markdown == "# Title\n\nEND"

    def test_the_label_names_the_marked_region_and_the_converter(self, fake_converter):
        extraction = extractor(fake_converter).extract(parse(PAGE, URL))

        assert extraction.extractor == "main(main)+fake 1.0"

    def test_the_label_names_the_body_when_there_is_no_marked_region(
        self, fake_converter
    ):
        page = parse("<html><body><p>Text</p></body></html>", URL)

        assert extractor(fake_converter).extract(page).extractor == (
            "main(body)+fake 1.0"
        )

    def test_the_metadata_is_the_pages(self, fake_converter):
        page = '<html lang="en"><head><title>Intro</title></head><body>x</body></html>'

        metadata = extractor(fake_converter).extract(parse(page, URL)).metadata

        assert (metadata.title, metadata.language) == ("Intro", "en")

    def test_the_metadata_is_read_before_the_pre_pass(self, fake_converter):
        def drop_lang(dom: Dom) -> None:
            del dom.root.attrib["lang"]

        page = parse('<html lang="en"><body>x</body></html>', URL)

        extraction = extractor(fake_converter, prepass=(drop_lang,)).extract(page)

        assert extraction.metadata.language == "en"

    def test_the_byline_is_read_in_the_extractors_main_content(self, fake_converter):
        asides = MainContent(selectors=("//aside",), min_text_share=0)
        page = parse(
            '<body><aside><a href="/author/bob">Bob</a></aside>'
            '<main><a href="/author/ada">Ada</a></main></body>',
            URL,
        )

        extraction = replace(extractor(fake_converter), main_content=asides).extract(
            page
        )

        assert extraction.metadata.author == "Bob"

    def test_markdown_with_text_has_no_diagnostic(self, fake_converter):
        fake_converter.markdown = "# Title"

        assert extractor(fake_converter).extract(parse(PAGE, URL)).diagnostics == ()

    @pytest.mark.parametrize("markdown", ["", " \n\t"])
    def test_empty_markdown_is_no_content(self, fake_converter, markdown):
        fake_converter.markdown = markdown

        extraction = extractor(fake_converter).extract(parse(PAGE, URL))

        assert [d.code for d in extraction.diagnostics] == [Code.NO_CONTENT]

    def test_no_content_is_judged_after_the_post_processing(self, fake_converter):
        fake_converter.markdown = "# Title"
        steps = (lambda _: "",)

        extraction = extractor(fake_converter, postprocess=steps).extract(
            parse(PAGE, URL)
        )

        assert [d.code for d in extraction.diagnostics] == [Code.NO_CONTENT]


class TestDefaultExtractor:
    def test_converts_the_marked_region_with_markdownify(self):
        extraction = DEFAULT_EXTRACTOR.extract(parse(PAGE, URL))

        assert extraction.markdown == "# Title"
        assert extraction.extractor == f"main(main)+{MARKDOWNIFY}"

    @pytest.mark.parametrize("tag", ["article", "section role='main'"])
    def test_an_article_or_role_main_is_a_marked_region(self, tag):
        page = f"<body><nav>Menu</nav><{tag}><p>Post</p></{tag.split()[0]}></body>"

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL))

        assert extraction.markdown == "Post"

    def test_related_post_cards_are_not_the_main_content(self):
        # Percona (ticket 06): the only articles are cards under 10 % of the text.
        cards = "".join(f"<article><a>Related {n}</a></article>" for n in range(3))
        page = f"<body><p>{'Post text. ' * 40}</p>{cards}</body>"

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL))

        assert extraction.markdown.startswith("Post text.")
        assert extraction.extractor == f"main(body)+{MARKDOWNIFY}"

    def test_an_empty_page_gives_empty_markdown(self):
        assert DEFAULT_EXTRACTOR.extract(parse("", URL)).markdown == ""

    def test_links_and_images_are_absolute(self):
        page = (
            '<main><p><a href="setup">Setup</a> <a href="#faq">FAQ</a></p>'
            '<img src="/i/e.gif" alt="e"></main>'
        )

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL))

        assert extraction.markdown == (
            "[Setup](https://example.com/setup) [FAQ](https://example.com/post#faq)"
            "\n\n![e](https://example.com/i/e.gif)"
        )

    def test_text_less_markers_become_text(self):
        page = (
            "<main><table><tr><th>Feature</th><th>Diff</th></tr>"
            '<tr><td>Lint</td><td><span class="icon--tick"></span></td></tr>'
            "</table></main>"
        )

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL))

        assert "| Lint | ✓ |" in extraction.markdown

    def test_has_no_post_processing(self):
        assert DEFAULT_EXTRACTOR.postprocess == ()
