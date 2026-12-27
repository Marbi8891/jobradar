"""Perfil de ejemplo para las pruebas. No corresponde a ninguna persona."""


def item(kind, name, level="", completed=True):
    return {"kind": kind, "name": name, "level": level, "years": None, "completed": completed, "detail": ""}


PROFILE = {
    "city": "Getafe",
    "items": [
        item("education", "Técnico en Gestión Administrativa", "FP Grado Medio"),
        item("education", "Desarrollo de Aplicaciones (DAM y DAW)", "FP Grado Superior", completed=False),
        item("education", "Ciberseguridad"),
        item("education", "Programación en Python"),
        item("education", "Administración y gestión empresarial"),
        item("experience", "Administración y gestión documental"),
        item("experience", "Atención al cliente"),
        item("skill", "Microsoft Excel", "Avanzado"),
        item("skill", "ContaPlus"),
        item("skill", "SQL"),
        item("skill", "Python"),
        item("skill", "Burp Suite"),
        item("language", "Español", "Nativo"),
        item("language", "Inglés", "B2"),
    ],
}
LOCATIONS = ["Getafe", "Leganés", "Madrid"]
