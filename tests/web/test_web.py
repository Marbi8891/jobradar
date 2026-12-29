"""Recorrido completo de una persona en la versión web, en escritorio y móvil."""

import json
import re
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe
from docx import Document
from playwright.sync_api import Page, expect
from pypdf import PdfReader

OFFER = """Empresa de servicios en Getafe selecciona auxiliar administrativo.
Requisitos:
- Imprescindible Excel avanzado
- Al menos 2 años de experiencia en puesto similar
Se ofrece:
- Contrato indefinido, jornada completa, modelo híbrido
- Salario: 19.000 - 21.000 € brutos/año"""


def accessible(page: Page) -> None:
    violations = Axe().run(page).response["violations"]
    assert [(v["id"], [n["html"][:120] for n in v["nodes"]]) for v in violations] == []
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "la página se desborda a lo ancho"


def visit(page: Page, route: str, heading: str) -> None:
    page.evaluate("(r) => { location.hash = r }", route)
    expect(page.get_by_role("heading", level=1)).to_have_text(heading)


def add_offer(page: Page, title: str = "Auxiliar administrativo", text: str = OFFER) -> None:
    visit(page, "#/ofertas/nueva", "Añadir oferta")
    page.get_by_label("Puesto", exact=True).fill(title)
    page.get_by_label("Descripción").fill(text)
    page.get_by_role("button", name="Leer datos del texto").click()
    expect(page.get_by_text("Datos rellenados")).to_be_visible()
    page.get_by_role("button", name="Guardar oferta").click()
    expect(page.get_by_role("heading", level=1)).to_have_text(title)


@pytest.fixture
def profile(page: Page) -> None:
    visit(page, "#/perfil", "Perfil")
    page.get_by_label("Nombre completo").fill("Ana Ejemplo")
    for button, name in (("Añadir a competencias", "Excel"), ("Añadir a experiencia", "Auxiliar administrativo")):
        page.get_by_role("button", name=button).click()
        page.locator(":focus").fill(name)
    page.get_by_label("Años").last.fill("3")
    page.get_by_role("button", name="Guardar perfil").click()
    expect(page.get_by_text("Perfil guardado")).to_be_visible()


def test_front_page(page: Page) -> None:
    expect(page.get_by_role("heading", level=1)).to_contain_text("Comprueba si una oferta encaja contigo")
    accessible(page)


@pytest.mark.usefixtures("profile")
def test_offer_from_reading_to_cv(page: Page, tmp_path: Path) -> None:
    add_offer(page)
    expect(page.locator(".big")).to_contain_text("/100")
    accessible(page)

    page.get_by_label("Estado").select_option(label="Candidatura enviada")
    page.get_by_role("button", name="Guardar estado").click()
    expect(page.locator(".history")).to_contain_text("a «Candidatura enviada»")

    page.reload()
    expect(page.get_by_label("Estado")).to_have_value("enviada")

    page.get_by_role("link", name="CV y cartas").click()
    page.get_by_role("button", name="Crear borrador").click()
    expect(page.get_by_text("Borrador creado")).to_be_visible()
    accessible(page)
    for kind in ("PDF", "DOCX", "TXT"):
        with page.expect_download() as download:
            page.get_by_role("button", name=kind, exact=True).click()
        file = tmp_path / download.value.suggested_filename
        download.value.save_as(file)
        text = {
            "PDF": lambda f: PdfReader(f).pages[0].extract_text(),
            "DOCX": lambda f: "\n".join(p.text for p in Document(str(f)).paragraphs),
            "TXT": lambda f: f.read_text("utf-8-sig"),
        }[kind](file)
        assert "Ana Ejemplo" in text

    routes = {
        "panel": "Panel",
        "ofertas": "Ofertas",
        "seguimiento": "Seguimiento",
        "perfil": "Perfil",
        "ajustes": "Ajustes",
    }
    for route, heading in routes.items():
        visit(page, f"#/{route}", heading)
        accessible(page)


@pytest.mark.usefixtures("profile")
def test_backup_restores_everything(page: Page, tmp_path: Path) -> None:
    add_offer(page)
    visit(page, "#/ajustes", "Ajustes")
    with page.expect_download() as download:
        page.get_by_role("button", name="Descargar mis datos").click()
    copy = tmp_path / "copia.json"
    download.value.save_as(copy)
    assert "Auxiliar administrativo" in json.dumps(json.loads(copy.read_text("utf-8")), ensure_ascii=False)

    page.get_by_role("button", name="Borrar todos mis datos").click()
    page.get_by_label("Escribe BORRAR").fill("borrar")
    page.get_by_role("button", name="Borrar todo", exact=True).click()
    expect(page.get_by_text("Datos borrados")).to_be_visible()

    visit(page, "#/ajustes", "Ajustes")
    page.get_by_label("Restaurar una copia").set_input_files(copy)
    page.get_by_role("button", name="Restaurar", exact=True).click()
    expect(page.get_by_text("Copia restaurada: 1 oferta")).to_be_visible()
    visit(page, "#/perfil", "Perfil")
    expect(page.get_by_label("Nombre completo")).to_have_value("Ana Ejemplo")


def test_offer_text_is_never_run_as_html(page: Page) -> None:
    add_offer(page, title="<img src=x onerror=alert(1)>", text="<script>alert(1)</script> Requisitos: Excel")
    assert page.locator("main img, main script").count() == 0


def test_natural_language_search(page: Page) -> None:
    add_offer(page)
    page.get_by_role("searchbox", name="Buscar entre tus ofertas").fill("administrativo híbrido en Getafe")
    page.get_by_role("button", name="Buscar", exact=True).click()
    expect(page).to_have_url(re.compile("q=administrativo"))
    expect(page.locator("main").get_by_role("link", name="Auxiliar administrativo")).to_be_visible()
