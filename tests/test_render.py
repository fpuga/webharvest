import pytest

from webharvest.fetch import Response
from webharvest.render import Rendered, RenderMode


pytestmark = pytest.mark.unit


def test_a_render_as_a_response_has_its_dom_as_body():
    rendered = Rendered(
        final_url="https://example.com/new",
        http_status=203,
        headers={"content-type": "text/html"},
        html="<p>Prix : 5 €</p>",
        waited_for="network idle",
    )

    assert rendered.as_response("https://example.com/old") == Response(
        url="https://example.com/old",
        final_url="https://example.com/new",
        status=203,
        headers={"content-type": "text/html"},
        body="<p>Prix : 5 €</p>".encode(),
    )


@pytest.mark.parametrize(
    ("mode", "uses_browser", "required"),
    [
        (RenderMode.AUTO, True, False),
        (RenderMode.ALWAYS, True, True),
        (RenderMode.NEVER, False, False),
    ],
)
def test_what_each_mode_asks_of_the_browser(mode, uses_browser, required):
    assert (mode.uses_browser, mode.required) == (uses_browser, required)
