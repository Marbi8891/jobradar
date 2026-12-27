"""Comprueba que un documento no afirme nada que no conste en el perfil. Reglas, sin IA."""

import re
from collections.abc import Sequence
from typing import Any

from app import text as t
from app.models import JobRequirement, ProfileItem

IN_PROGRESS = re.compile(r"en curso|cursando|estudiante|estudio|estudiando|actualmente|finalizando")
YEARS = re.compile(r"(\d+(?:[.,]\d+)?)\s*anos")
PLACEHOLDER = re.compile(r"\[[^\]\n]{2,60}\]")


def truth_warnings(
    content: str, items: Sequence[ProfileItem], profile_text: str, offer_text: str, *, is_cv: bool
) -> list[str]:
    """Avisos sobre afirmaciones sin respaldo. Una carta puede nombrar algo de la oferta sin atribuírselo."""
    own = "\n".join([profile_text, *(f"{i.name} {i.level} {i.detail}" for i in items)])
    n, warnings = t.normalize(content), []
    for vocabulary in (t.SKILLS, t.DEGREES, t.LANGUAGES):
        backed, asked = set(t.find_all(own, vocabulary)), set(t.find_all(offer_text, vocabulary))
        for term in t.find_all(content, vocabulary):
            implied = set(t.IMPLIED_BY.get(term, ())) & backed
            if term in backed or implied:
                continue
            hint = " Lo pide la oferta: comprueba que el texto no diga que lo tienes." if term in asked else ""
            warnings.append(f"Menciona «{term}», que no consta en tu perfil.{hint if not is_cv else ''}")

    for item in items:
        if item.kind != "language" or not item.level:
            continue
        for term in t.LANGUAGES.get(item.name, ()):
            for claimed in re.findall(rf"\b{term}\b[^.,;\n]{{0,15}}?\b([abc][12]|nativo)\b", n):
                if t.LEVELS[claimed.upper()] > t.LEVELS.get(item.level.upper(), 9):
                    warnings.append(f"Dice {item.name} {claimed.upper()} y en tu perfil consta {item.level}.")

    years = [i.years for i in items if i.kind == "experience" and i.years]
    allowed = {*years, sum(years), *(float(y.replace(",", ".")) for y in YEARS.findall(t.normalize(own)))}
    for raw in dict.fromkeys(YEARS.findall(n)):
        if float(raw.replace(",", ".")) not in allowed:
            warnings.append(f"Dice «{raw} años», una cifra que no sale de tu perfil.")

    for item in items:
        if item.kind != "education" or item.completed:
            continue
        for degree in t.find_all(item.name, t.DEGREES):
            for line in re.split(r"\n|\.\s", content):
                if degree in t.find_all(line, t.DEGREES) and not IN_PROGRESS.search(t.normalize(line)):
                    warnings.append(f"Presenta «{item.name}» como terminada, y en tu perfil está en curso.")
                    break

    warnings += [f"Queda por rellenar: {p}" for p in dict.fromkeys(PLACEHOLDER.findall(content))]
    return list(dict.fromkeys(warnings))


def ats_keywords(
    content: str, items: Sequence[ProfileItem], requirements: Sequence[JobRequirement]
) -> list[dict[str, Any]]:
    """Palabras clave de la oferta: presentes, omitidas (las tienes y no salen) o ausentes del perfil."""
    own = "\n".join(i.name for i in items)
    result = []
    for req in requirements:
        if req.kind == "experience" or req.name in t.EDUCATION_LEVELS:
            continue
        vocabulary = {"skill": t.SKILLS, "language": t.LANGUAGES}.get(req.kind, t.DEGREES)
        wanted = set(t.find_all(req.name, vocabulary))

        def appears(text: str, name: str = req.name, vocabulary: Any = vocabulary, wanted: set[str] = wanted) -> bool:
            return t.has_term(t.normalize(text), t.normalize(name)) or bool(wanted & set(t.find_all(text, vocabulary)))

        status = "present" if appears(content) else "omitted" if appears(own) else "gap"
        if status == "present" and not appears(own):
            status = "gap"
        result.append({"name": req.name, "status": status, "mandatory": req.mandatory})
    return result
