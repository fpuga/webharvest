from dataclasses import replace
from importlib.metadata import version

import pytest

from webharvest.convert import Converter
from webharvest.diagnostics import Code
from webharvest.dom import Dom, parse
from webharvest.extract import (
    DEFAULT_EXTRACTOR,
    Extractor,
    MarkdownStep,
    trim_whitespace,
)
from webharvest.loss import DEFAULT_LOSS_DETECTOR
from webharvest.main_content import DEFAULT_MAIN_CONTENT, MainContent
from webharvest.prepass import PREPASS_STEPS, DomStep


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
        loss=DEFAULT_LOSS_DETECTOR,
    )


class TestExtract:
    def test_the_converter_gets_the_main_content_html(
        self, fake_image_sink, fake_converter
    ):
        extractor(fake_converter).extract(parse(PAGE, URL), images=fake_image_sink)

        assert fake_converter.calls == ["<main><h1>Title</h1></main>"]

    def test_the_markdown_is_the_converters(self, fake_image_sink, fake_converter):
        fake_converter.markdown = "# Title"

        extraction = extractor(fake_converter).extract(
            parse(PAGE, URL), images=fake_image_sink
        )

        assert extraction.markdown == "# Title"

    def test_the_pre_pass_steps_change_the_tree_in_order_first(
        self, fake_image_sink, fake_converter
    ):
        def rename(dom: Dom) -> None:
            dom.root.find(".//h1").text = "Renamed"

        def shout(dom: Dom) -> None:
            heading = dom.root.find(".//h1")
            heading.text = heading.text.upper()

        extractor(fake_converter, prepass=(rename, shout)).extract(
            parse(PAGE, URL), images=fake_image_sink
        )

        assert fake_converter.calls == ["<main><h1>RENAMED</h1></main>"]

    def test_the_post_processing_steps_run_in_order_last(
        self, fake_image_sink, fake_converter
    ):
        fake_converter.markdown = "# Title"
        steps = (lambda md: md + "\n\nend", lambda md: md.replace("end", "END"))

        extraction = extractor(fake_converter, postprocess=steps).extract(
            parse(PAGE, URL), images=fake_image_sink
        )

        assert extraction.markdown == "# Title\n\nEND"

    def test_the_label_names_the_marked_region_and_the_converter(
        self, fake_image_sink, fake_converter
    ):
        extraction = extractor(fake_converter).extract(
            parse(PAGE, URL), images=fake_image_sink
        )

        assert extraction.extractor == "main(main)+fake 1.0"

    def test_the_label_names_the_body_when_there_is_no_marked_region(
        self, fake_image_sink, fake_converter
    ):
        page = parse("<html><body><p>Text</p></body></html>", URL)

        extraction = extractor(fake_converter).extract(page, images=fake_image_sink)

        assert extraction.extractor == "main(body)+fake 1.0"

    def test_images_are_localised_after_the_pre_pass_in_the_main_content(
        self, fake_image_sink, fake_converter
    ):
        page = parse(
            '<body><aside><img src="/ad.png"></aside>'
            '<main><img data-src="/i/a.png" alt="A"></main></body>',
            URL,
        )
        fake_image_sink.localise_as(
            "https://example.com/i/a.png", "post.images/01-a.png"
        )

        extractor(fake_converter, prepass=PREPASS_STEPS).extract(
            page, images=fake_image_sink
        )

        assert fake_image_sink.calls == [("https://example.com/i/a.png", 1)]
        assert fake_converter.calls == [
            (
                '<main><img data-src="/i/a.png" alt="A"'
                ' src="post.images/01-a.png" title="https://example.com/i/a.png"></main>'
            )
        ]

    def test_failed_images_are_reported_before_no_content(
        self, fake_image_sink, fake_converter
    ):
        fake_converter.markdown = ""
        page = parse('<main><img src="https://example.com/a.png"></main>', URL)
        fake_image_sink.fail("https://example.com/a.png", "HTTP 404 (Not Found)")

        extraction = extractor(fake_converter).extract(page, images=fake_image_sink)

        assert [d.code for d in extraction.diagnostics] == [
            Code.IMAGE_DOWNLOAD_FAILED,
            Code.NO_CONTENT,
        ]

    def test_the_metadata_is_the_pages(self, fake_image_sink, fake_converter):
        page = '<html lang="en"><head><title>Intro</title></head><body>x</body></html>'

        metadata = (
            extractor(fake_converter)
            .extract(parse(page, URL), images=fake_image_sink)
            .metadata
        )

        assert (metadata.title, metadata.language) == ("Intro", "en")

    def test_the_metadata_is_read_before_the_pre_pass(
        self, fake_image_sink, fake_converter
    ):
        def drop_lang(dom: Dom) -> None:
            del dom.root.attrib["lang"]

        page = parse('<html lang="en"><body>x</body></html>', URL)

        extraction = extractor(fake_converter, prepass=(drop_lang,)).extract(
            page, images=fake_image_sink
        )

        assert extraction.metadata.language == "en"

    def test_the_byline_is_read_in_the_extractors_main_content(
        self, fake_image_sink, fake_converter
    ):
        asides = MainContent(selectors=("//aside",), min_text_share=0)
        page = parse(
            '<body><aside><a href="/author/bob">Bob</a></aside>'
            '<main><a href="/author/ada">Ada</a></main></body>',
            URL,
        )

        extraction = replace(extractor(fake_converter), main_content=asides).extract(
            page, images=fake_image_sink
        )

        assert extraction.metadata.author == "Bob"

    def test_markdown_with_text_has_no_diagnostic(
        self, fake_image_sink, fake_converter
    ):
        fake_converter.markdown = "# Title"

        assert (
            extractor(fake_converter)
            .extract(parse(PAGE, URL), images=fake_image_sink)
            .diagnostics
            == ()
        )

    @pytest.mark.parametrize("markdown", ["", " \n\t"])
    def test_empty_markdown_is_no_content(
        self, fake_image_sink, fake_converter, markdown
    ):
        fake_converter.markdown = markdown

        extraction = extractor(fake_converter).extract(
            parse(PAGE, URL), images=fake_image_sink
        )

        assert [d.code for d in extraction.diagnostics] == [Code.NO_CONTENT]

    def test_no_content_is_judged_after_the_post_processing(
        self, fake_image_sink, fake_converter
    ):
        fake_converter.markdown = "# Title"
        steps = (lambda _: "",)

        extraction = extractor(fake_converter, postprocess=steps).extract(
            parse(PAGE, URL), images=fake_image_sink
        )

        assert [d.code for d in extraction.diagnostics] == [Code.NO_CONTENT]


class TestLoss:
    def test_lost_structure_is_suspected_loss(self, fake_image_sink, fake_converter):
        fake_converter.markdown = "Alpha\nBravo\nCharlie"
        page = parse(
            "<main><ul><li>Alpha</li><li>Bravo</li><li>Charlie</li></ul></main>", URL
        )

        extraction = extractor(fake_converter).extract(page, images=fake_image_sink)

        assert [(d.code, d.detail) for d in extraction.diagnostics] == [
            (Code.SUSPECTED_LOSS, "li 3→0")
        ]

    def test_only_the_main_content_is_compared(self, fake_image_sink, fake_converter):
        fake_converter.markdown = "Post text"
        page = parse(
            "<body><nav><ul><li>Home</li><li>Blog</li><li>About</li></ul></nav>"
            "<main><p>Post text</p></main></body>",
            URL,
        )

        extraction = extractor(fake_converter).extract(page, images=fake_image_sink)

        assert extraction.diagnostics == ()

    def test_the_loss_is_judged_on_the_final_markdown(
        self, fake_image_sink, fake_converter
    ):
        fake_converter.markdown = "* Alpha\n* Bravo\n* Charlie"
        steps = (lambda md: md.replace("* ", ""),)
        page = parse(
            "<main><ul><li>Alpha</li><li>Bravo</li><li>Charlie</li></ul></main>", URL
        )

        extraction = extractor(fake_converter, postprocess=steps).extract(
            page, images=fake_image_sink
        )

        assert [d.code for d in extraction.diagnostics] == [Code.SUSPECTED_LOSS]

    def test_failed_images_are_reported_before_a_loss(
        self, fake_image_sink, fake_converter
    ):
        fake_converter.markdown = "Alpha Bravo Charlie"
        page = parse(
            '<main><img src="https://example.com/a.png" alt="Alpha">'
            '<img src="https://example.com/b.png" alt="Bravo">'
            '<img src="https://example.com/c.png" alt="Charlie"></main>',
            URL,
        )
        for name in "abc":
            fake_image_sink.fail(
                f"https://example.com/{name}.png", "HTTP 404 (Not Found)"
            )

        extraction = extractor(fake_converter).extract(page, images=fake_image_sink)

        assert [d.code for d in extraction.diagnostics] == [
            Code.IMAGE_DOWNLOAD_FAILED,
            Code.SUSPECTED_LOSS,
        ]


class TestDefaultExtractor:
    def test_converts_the_marked_region_with_markdownify(self, fake_image_sink):
        extraction = DEFAULT_EXTRACTOR.extract(parse(PAGE, URL), images=fake_image_sink)

        assert extraction.markdown == "# Title\n"
        assert extraction.extractor == f"main(main)+{MARKDOWNIFY}"

    @pytest.mark.parametrize("tag", ["article", "section role='main'"])
    def test_an_article_or_role_main_is_a_marked_region(self, fake_image_sink, tag):
        page = f"<body><nav>Menu</nav><{tag}><p>Post</p></{tag.split()[0]}></body>"

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL), images=fake_image_sink)

        assert extraction.markdown == "Post\n"

    def test_related_post_cards_are_not_the_main_content(self, fake_image_sink):
        # Percona (ticket 06): the only articles are cards under 10 % of the text.
        cards = "".join(f"<article><a>Related {n}</a></article>" for n in range(3))
        page = f"<body><p>{'Post text. ' * 40}</p>{cards}</body>"

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL), images=fake_image_sink)

        assert extraction.markdown.startswith("Post text.")
        assert extraction.extractor == f"main(body)+{MARKDOWNIFY}"

    def test_an_empty_page_gives_empty_markdown(self, fake_image_sink):
        assert (
            DEFAULT_EXTRACTOR.extract(parse("", URL), images=fake_image_sink).markdown
            == ""
        )

    def test_links_and_images_are_absolute(self, fake_image_sink):
        page = (
            '<main><p><a href="setup">Setup</a> <a href="#faq">FAQ</a></p>'
            '<img src="/i/e.gif" alt="e"></main>'
        )
        fake_image_sink.localise_as(
            "https://example.com/i/e.gif", "https://example.com/i/e.gif"
        )

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL), images=fake_image_sink)

        assert extraction.markdown == (
            "[Setup](https://example.com/setup) [FAQ](https://example.com/post#faq)"
            "\n\n![e](https://example.com/i/e.gif)\n"
        )

    def test_text_less_markers_become_text(self, fake_image_sink):
        page = (
            "<main><table><tr><th>Feature</th><th>Diff</th></tr>"
            '<tr><td>Lint</td><td><span class="icon--tick"></span></td></tr>'
            "</table></main>"
        )

        extraction = DEFAULT_EXTRACTOR.extract(parse(page, URL), images=fake_image_sink)

        assert "| Lint | ✓ |" in extraction.markdown

    def test_its_only_post_processing_trims_the_whitespace(self):
        assert DEFAULT_EXTRACTOR.postprocess == (trim_whitespace,)


class TestTrimWhitespace:
    @pytest.mark.parametrize(
        "markdown",
        ["# Title\n\nText", "\n\n# Title\n\nText\n\n\n", "  # Title\n\nText  "],
    )
    def test_the_whitespace_around_the_markdown_goes_and_one_newline_ends_it(
        self, markdown
    ):
        assert trim_whitespace(markdown) == "# Title\n\nText\n"

    @pytest.mark.parametrize("markdown", ["", " \n\n "])
    def test_markdown_of_only_whitespace_is_empty(self, markdown):
        assert trim_whitespace(markdown) == ""

    def test_whitespace_inside_the_markdown_is_kept(self):
        assert trim_whitespace("a\n\n\n    code\n") == "a\n\n\n    code\n"
