"""Prueba la versión que publica GitHub Pages (docs/) en un navegador real."""

import os
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

DOCS = Path(__file__).parents[2] / "docs"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture(scope="session")
def url() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(DOCS)))
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        # JOBRADAR_BROWSER=chrome usa el Chrome instalado en lugar del Chromium de Playwright.
        browser = p.chromium.launch(channel=os.environ.get("JOBRADAR_BROWSER"))
        yield browser
        browser.close()


@pytest.fixture(params=[(1280, 800), (375, 800)], ids=["escritorio", "movil"])
def page(request: pytest.FixtureRequest, browser: Browser, url: str) -> Iterator[Page]:
    """Falla si la página da un error o pide algo a otro servidor: promete que nada sale del navegador."""
    width, height = request.param
    context = browser.new_context(viewport={"width": width, "height": height}, locale="es-ES", reduced_motion="reduce")
    page = context.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda e: problems.append(f"error: {e}"))
    page.on("console", lambda m: problems.append(f"consola: {m.text}") if m.type == "error" else None)
    page.on(
        "request",
        lambda r: problems.append(f"externo: {r.url}") if not r.url.startswith((url, "blob:", "data:")) else None,
    )
    page.goto(url)
    yield page
    context.close()
    assert problems == []
