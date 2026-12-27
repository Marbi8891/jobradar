"""Convierte una consulta en español en filtros estructurados. Reglas, sin IA."""

import re

from pydantic import BaseModel

from app import text as t
from app.extract import parse_contract, parse_modality, parse_workday

STOP = set(
    "encuentra encuentrame busca buscame buscar quiero necesito dame muestra muestrame ver trabajo trabajos empleo "
    "empleos oferta ofertas puesto puestos vacante vacantes de del en para con y o a al la el los las un una unos "
    "unas que sea sean por mi me cerca zona comunidad como mas menos menor mayor superior superiores minimo desde "
    "salario salarios sueldo sueldos euros euro eur brutos bruto anuales anual ano al mes experiencia sin jornada "
    "contrato modalidad hibrido hibrida hibridos hibridas remoto remota teletrabajo presencial presenciales "
    "completa parcial media indefinido indefinida temporal temporales tiempo completo sector partir".split()
)
SALARY = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+\s*k\b|\d{4,6})")


class Filters(BaseModel):
    text: str = ""
    location: str = ""
    region: bool = False
    modality: str | None = None
    contract: str | None = None
    workday: str | None = None
    salary_min: int | None = None
    no_experience: bool = False
    junior: bool = False  # Como máximo dos años de experiencia


def parse_query(query: str) -> Filters:
    n = t.normalize(query)
    rest = n
    filters = Filters(modality=parse_modality(n), contract=parse_contract(n), workday=parse_workday(n))

    if t.has_term(n, "comunidad de madrid"):
        filters.region = True
        rest = rest.replace("comunidad de madrid", " ")
    elif places := t.find_locations(query):
        filters.location = places[0]
        rest = rest.replace(t.normalize(places[0]), " ")

    if match := SALARY.search(rest):
        raw = match.group(1)
        value = int(raw.rstrip("k ")) * 1000 if raw.endswith("k") else int(raw.replace(".", ""))
        if value >= 5000:
            filters.salary_min = value
        rest = rest.replace(raw, " ")

    if re.search(r"sin experiencia|primer empleo", n):
        filters.no_experience = True
        rest = rest.replace("primer empleo", " ")

    if t.has_term(n, "junior"):
        filters.junior = True
        rest = rest.replace("junior", " ")

    # El texto libre conserva las tildes originales para que el diccionario español las trate bien.
    kept = set(re.findall(r"[\w#+.]+", rest)) - STOP
    words = [w for w in re.findall(r"[\w#+.]+", query) if t.normalize(w).strip(".") in kept]
    filters.text = " ".join(w.strip(".") for w in words if w.strip("."))
    return filters
