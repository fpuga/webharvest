import pytest

from tests.fakes import FakeRenderer
from tests.helpers import html_response, load_fixture
from webharvest.diagnostics import Code, Diagnostic
from webharvest.dom import parse
from webharvest.escalation import (
    MIN_MAIN_CONTENT_CHARS,
    MIN_NOSCRIPT_CHARS,
    EscalationSignal,
    SignalKind,
    UnusableRenderError,
    escalation_signals,
    render_page,
    render_reason,
)
from webharvest.main_content import DEFAULT_MAIN_CONTENT
from webharvest.render import RenderMode


pytestmark = pytest.mark.unit

URL = "https://example.com/pricing"
TEXT = "A paragraph long enough to be the content of a real page. " * 5


def signals(html: str) -> tuple[EscalationSignal, ...]:
    return escalation_signals(parse(html, URL), DEFAULT_MAIN_CONTENT)


class TestLoadingIndicator:
    def test_aria_busy_in_the_main_content_fires(self):
        html = f"<body><main><p>{TEXT}</p><span aria-busy='true'>Loading</span></main></body>"

        assert signals(html) == (
            EscalationSignal(SignalKind.LOADING_INDICATOR, '<span aria-busy="true">'),
        )

    def test_a_status_with_text_fires(self):
        html = (
            f"<body><main><p>{TEXT}</p><div role='status'>Loading…</div></main></body>"
        )

        assert signals(html) == (
            EscalationSignal(SignalKind.LOADING_INDICATOR, '<div role="status">'),
        )

    def test_an_empty_status_does_not_fire(self):
        # A live region waiting for announcements (Postgres.ai's blog).
        html = f"<body><main><p>{TEXT}</p><span role='status'> </span></main></body>"

        assert signals(html) == ()

    def test_an_indeterminate_progress_bar_fires(self):
        # WAI-ARIA 1.2: aria-valuenow is omitted when the value is indeterminate.
        html = f"<body><main><p>{TEXT}</p><div role='progressbar'></div></main></body>"

        assert signals(html) == (
            EscalationSignal(SignalKind.LOADING_INDICATOR, '<div role="progressbar">'),
        )

    def test_a_progress_bar_with_a_value_does_not_fire(self):
        # A reading-progress bar (Postgres.ai's blog).
        bar = (
            "<div role='progressbar' aria-label='Reading progress' aria-valuenow='0'>"
            "<span aria-hidden='true'>░░░░ 0%</span></div>"
        )
        html = f"<body><main><p>{TEXT}</p>{bar}</main></body>"

        assert signals(html) == ()

    def test_a_busy_progress_bar_with_a_value_fires(self):
        bar = "<div role='progressbar' aria-valuenow='40' aria-busy='true'></div>"
        html = f"<body><main><p>{TEXT}</p>{bar}</main></body>"

        assert signals(html) == (
            EscalationSignal(
                SignalKind.LOADING_INDICATOR,
                '<div role="progressbar" aria-busy="true">',
            ),
        )

    def test_its_evidence_counts_the_other_indicators(self):
        busy = "<span role='status' aria-busy='true'>Loading price</span>"
        html = f"<body><main><p>{TEXT}</p>{busy * 4}</main></body>"

        assert signals(html) == (
            EscalationSignal(
                SignalKind.LOADING_INDICATOR,
                '<span role="status" aria-busy="true"> and 3 more',
            ),
        )

    def test_aria_busy_false_does_not_fire(self):
        html = (
            f"<body><main><p>{TEXT}</p><span aria-busy='false'>x</span></main></body>"
        )

        assert signals(html) == ()

    def test_an_indicator_outside_the_main_content_does_not_fire(self):
        html = (
            f"<body><nav><span role='status'>Loading</span></nav>"
            f"<main><p>{TEXT}</p></main></body>"
        )

        assert signals(html) == ()


class TestEmptySpaRoot:
    @pytest.mark.parametrize("root_id", ["app", "root", "__next", "__nuxt"])
    def test_an_empty_root_anywhere_fires(self, root_id):
        html = f"<body><main><p>{TEXT}</p></main><div id='{root_id}'> </div></body>"

        assert signals(html) == (
            EscalationSignal(SignalKind.EMPTY_SPA_ROOT, f"#{root_id}"),
        )

    def test_a_root_with_only_a_script_is_empty(self):
        html = (
            f"<body><main><p>{TEXT}</p></main>"
            "<div id='app'><script>start()</script><noscript>Enable JS</noscript></div>"
            "</body>"
        )

        assert signals(html) == (EscalationSignal(SignalKind.EMPTY_SPA_ROOT, "#app"),)

    def test_a_root_with_text_does_not_fire(self):
        html = f"<body><div id='root'><main><p>{TEXT}</p></main></div></body>"

        assert signals(html) == ()

    def test_another_empty_id_does_not_fire(self):
        html = f"<body><main><p>{TEXT}</p></main><div id='application'></div></body>"

        assert signals(html) == ()


class TestNearEmptyMainContent:
    def test_a_shell_without_text_fires(self):
        html = "<body><main><script>render()</script></main></body>"

        assert signals(html) == (
            EscalationSignal(
                SignalKind.NEAR_EMPTY_MAIN_CONTENT, "0 characters of text"
            ),
        )

    def test_text_just_under_the_limit_fires(self):
        text = "x" * (MIN_MAIN_CONTENT_CHARS - 1)

        assert signals(f"<body><main><p>{text}</p></main></body>") == (
            EscalationSignal(
                SignalKind.NEAR_EMPTY_MAIN_CONTENT,
                f"{MIN_MAIN_CONTENT_CHARS - 1} characters of text",
            ),
        )

    def test_text_at_the_limit_does_not_fire(self):
        text = "x" * MIN_MAIN_CONTENT_CHARS

        assert signals(f"<body><main><p>{text}</p></main></body>") == ()

    def test_the_main_content_is_measured_not_the_whole_page(self):
        html = (
            f"<body><nav>{TEXT}</nav><main><p>{TEXT}</p></main>"
            f"<footer>{TEXT}</footer></body>"
        )

        assert signals(html) == ()

    def test_a_page_served_inside_noscript_does_not_fire(self):
        assert signals(load_fixture("noscript-content", "discourse-thread.html")) == ()

    @pytest.mark.parametrize(
        "notice",
        [
            "You need to enable JavaScript to run this app.",
            # AWS WAF's, the longest notice of the corpus.
            (
                "JavaScript is disabled. In order to continue, we need to verify that"
                " you're not a robot. This requires JavaScript. Enable JavaScript and"
                " then reload the page."
            ),
            "x" * (MIN_NOSCRIPT_CHARS - 1),
        ],
    )
    def test_a_noscript_that_only_asks_for_javascript_fires(self, notice):
        html = f"<body><noscript><p>{notice}</p></noscript><div></div></body>"

        assert signals(html) == (
            EscalationSignal(
                SignalKind.NEAR_EMPTY_MAIN_CONTENT, "0 characters of text"
            ),
        )

    def test_noscript_text_at_its_limit_does_not_fire(self):
        text = "x" * MIN_NOSCRIPT_CHARS

        assert signals(f"<body><noscript><p>{text}</p></noscript></body>") == ()

    def test_a_notice_does_not_add_up_with_the_visible_text(self):
        text = "x" * (MIN_MAIN_CONTENT_CHARS - 1)
        html = (
            f"<body><main><p>{text}</p>"
            "<noscript>Please enable JavaScript.</noscript></main></body>"
        )

        assert [signal.kind for signal in signals(html)] == [
            SignalKind.NEAR_EMPTY_MAIN_CONTENT
        ]


class TestEscalationSignals:
    def test_every_signal_that_fires_in_their_kinds_order(self):
        html = "<body><div id='app'></div><main><p role='status'>Wait</p></main></body>"

        assert [signal.kind for signal in signals(html)] == [
            SignalKind.LOADING_INDICATOR,
            SignalKind.EMPTY_SPA_ROOT,
            SignalKind.NEAR_EMPTY_MAIN_CONTENT,
        ]

    def test_a_signal_reads_as_its_kind_and_evidence(self):
        assert str(EscalationSignal(SignalKind.EMPTY_SPA_ROOT, "#app")) == (
            "empty SPA root #app"
        )

    def test_a_page_with_content_fires_none(self):
        assert signals(f"<body><main><h1>Title</h1><p>{TEXT}</p></main></body>") == ()


SHELL = "<body><div id='app'></div></body>"
ARTICLE = f"<body><main><p>{TEXT}</p></main></body>"


class TestRenderReason:
    def test_auto_names_the_signals_that_fire(self):
        reason = render_reason(parse(SHELL, URL), RenderMode.AUTO, DEFAULT_MAIN_CONTENT)

        assert reason == (
            "empty SPA root #app; near-empty main content 0 characters of text"
        )

    def test_auto_does_not_render_when_none_fires(self):
        page = parse(ARTICLE, URL)

        assert render_reason(page, RenderMode.AUTO, DEFAULT_MAIN_CONTENT) is None

    def test_always_renders_whatever_fires(self):
        page = parse(ARTICLE, URL)

        assert render_reason(page, RenderMode.ALWAYS, DEFAULT_MAIN_CONTENT) == (
            "--render always"
        )

    def test_never_does_not_render_whatever_fires(self):
        page = parse(SHELL, URL)

        assert render_reason(page, RenderMode.NEVER, DEFAULT_MAIN_CONTENT) is None


class TestRenderPage:
    def test_the_render_as_the_page_to_extract(self, fake_renderer: FakeRenderer):
        moved = "https://example.com/plans"
        fake_renderer.renders(URL, ARTICLE, final_url=moved)

        page = render_page(URL, fake_renderer, "--render always")

        assert (page.response.url, page.response.final_url) == (URL, moved)
        assert page.dom.url == moved
        assert page.diagnostic == Diagnostic(
            Code.RENDERED, "--render always; waited for network idle"
        )

    def test_a_render_error_is_unusable_without_a_response(
        self, fake_renderer: FakeRenderer
    ):
        fake_renderer.fail(URL, Code.DNS_ERROR, "net::ERR_NAME_NOT_RESOLVED")

        with pytest.raises(UnusableRenderError) as raised:
            render_page(URL, fake_renderer, "--render always")

        assert raised.value.diagnostic == Diagnostic(
            Code.DNS_ERROR, "net::ERR_NAME_NOT_RESOLVED"
        )
        assert raised.value.response is None

    def test_a_render_the_gate_refuses_is_unusable_with_its_response(
        self, fake_renderer: FakeRenderer
    ):
        fake_renderer.renders(URL, "", status=404, headers={})

        with pytest.raises(UnusableRenderError) as raised:
            render_page(URL, fake_renderer, "--render always")

        assert raised.value.diagnostic.code is Code.HTTP_ERROR
        assert raised.value.response is not None
        assert raised.value.response.status == 404


class TestStaticKept:
    def test_render_unavailable_stays_itself(self):
        unusable = UnusableRenderError(
            Diagnostic(Code.RENDER_UNAVAILABLE, "no Chrome found")
        )

        assert unusable.static_kept("empty SPA root #app") == Diagnostic(
            Code.RENDER_UNAVAILABLE, "no Chrome found; empty SPA root #app"
        )

    def test_render_error_stays_itself(self):
        unusable = UnusableRenderError(Diagnostic(Code.RENDER_ERROR, "did not load"))

        assert unusable.static_kept("#app") == Diagnostic(
            Code.RENDER_ERROR, "did not load; #app"
        )

    def test_another_code_becomes_the_start_of_a_render_error(self):
        unusable = UnusableRenderError(Diagnostic(Code.NO_CONTENT, "no text"))

        assert unusable.static_kept("#app") == Diagnostic(
            Code.RENDER_ERROR, "no_content: no text; #app"
        )

    def test_an_error_status_names_its_number(self):
        response = html_response(URL, "", status=404)
        unusable = UnusableRenderError(
            Diagnostic(Code.HTTP_ERROR, "Not Found"), response
        )

        assert unusable.static_kept("#app") == Diagnostic(
            Code.RENDER_ERROR, "http_error: 404 Not Found; #app"
        )
