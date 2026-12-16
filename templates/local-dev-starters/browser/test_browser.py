"""Exercise a synthetic UI in a new headless browser context."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect


@pytest.fixture(scope="module")
def demo_url():
    fixture = Path(__file__).resolve().parent / "fixture"
    handler = partial(SimpleHTTPRequestHandler, directory=str(fixture))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.fixture
def demo(page, demo_url):
    # Block non-fixture requests at this browser-context layer, not at OS level.
    origin = urlsplit(demo_url).netloc
    page.context.route("**/*", lambda route: route.continue_()
                       if (urlsplit(route.request.url).scheme,
                           urlsplit(route.request.url).netloc) == ("http", origin)
                       else route.abort())
    page.goto(demo_url + "/index.html", timeout=5000)
    return page


def test_add_and_reload(demo):
    demo.get_by_role("textbox", name="Item", exact=True).fill("Synthetic check")
    demo.get_by_role("button", name="Add").click()
    expect(demo.get_by_role("listitem")).to_have_text(["Synthetic check"])
    demo.reload(timeout=5000)
    expect(demo.get_by_role("listitem")).to_have_text(["Synthetic check"])


def test_empty_value_is_not_added(demo):
    demo.get_by_role("button", name="Add").click()
    expect(demo.get_by_role("status")).to_have_text("Enter an item.")
    expect(demo.get_by_role("listitem")).to_have_count(0)
