import io
import re
from pathlib import Path

from docx import Document as Docx
from docx.shared import Pt
from fpdf import FPDF

from app import text as t

FONTS = Path(__file__).resolve().parent / "fonts"
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def blocks(content: str) -> list[tuple[str, str]]:
    result = []
    for line in CONTROL.sub("", content).splitlines():
        line = line.strip()
        kind = next(
            (k for p, k in (("### ", "h3"), ("## ", "h2"), ("# ", "h1"), ("- ", "li")) if line.startswith(p)), "p"
        )
        result.append((kind, line.lstrip("#").strip() if kind[0] == "h" else line[2:] if kind == "li" else line))
    return result


def to_txt(content: str) -> bytes:
    return "\n".join(f"- {x}" if k == "li" else x for k, x in blocks(content)).encode("utf-8-sig")


def to_docx(content: str, title: str) -> bytes:
    """Una columna, estilos nativos y sin tablas: lo que mejor leen los ATS."""
    doc = Docx()
    doc.core_properties.title, doc.core_properties.author = title, ""
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    styles = {"h1": "Title", "h2": "Heading 1", "h3": "Heading 2", "li": "List Bullet", "p": "Normal"}
    for kind, line in blocks(content):
        if line:
            paragraph = doc.add_paragraph(line, style=styles[kind])
            paragraph.paragraph_format.space_after = Pt(4 if kind == "li" else 6)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def to_pdf(content: str, title: str) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_title(title)
    pdf.set_lang("es")
    pdf.set_margin(20)
    pdf.set_auto_page_break(True, 18)
    for style, name in (("", "regular"), ("B", "bold")):
        pdf.add_font("Atkinson", style, FONTS / f"{name}.ttf")
    pdf.add_page()
    looks = {
        "h1": ("B", 20, 9, 1),
        "h2": ("B", 13, 6.5, 1),
        "h3": ("B", 11, 5.6, 0),
        "li": ("", 11, 5.6, 1),
        "p": ("", 11, 5.6, 1),
    }
    for kind, line in blocks(content):
        if not line:
            pdf.ln(3)
            continue
        style, size, height, after = looks[kind]
        pdf.set_font("Atkinson", style, size)
        if kind in ("h2", "h3") and pdf.will_page_break(24):  # no deja un título solo al pie
            pdf.add_page()
        if kind == "li":
            pdf.cell(5, height, "•")
        pdf.multi_cell(0, height, line, align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(after)
    return bytes(pdf.output())


def filename(kind: str, company: str, title: str, extension: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", t.normalize(f"{kind} {company} {title}")).strip("-")[:80]
    return f"{slug}.{extension}"
