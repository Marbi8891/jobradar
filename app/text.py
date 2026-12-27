"""Vocabulario y normalización compartidos por el extractor, el buscador y la compatibilidad."""

import re
import unicodedata

MODALITIES = {"remoto": "Teletrabajo", "hibrido": "Híbrido", "presencial": "Presencial"}
CONTRACTS = {"indefinido": "Indefinido", "temporal": "Temporal", "practicas": "Prácticas"}
WORKDAYS = {"completa": "Jornada completa", "parcial": "Jornada parcial"}
LEVELS = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "NATIVO": 7}

# Sector -> expresiones que lo identifican, de más a menos específico.
SECTORS: dict[str, tuple[str, ...]] = {
    "Ciberseguridad": ("ciberseguridad", "cybersecurity", "seguridad informatica", "pentester", "analista soc"),
    "Desarrollo Python": ("python",),
    "Soporte técnico": ("soporte tecnico", "helpdesk", "help desk", "service desk", "soporte it",
                        "tecnico de soporte", "microinformatica"),
    "Informática": ("informatica", "informatico", "desarrollador", "desarrolladora", "programador",
                    "programadora", "developer", "sistemas"),
    "Auxiliar administrativo": ("auxiliar administrativo", "auxiliar administrativa", "auxiliar de oficina"),
    "Gestión empresarial": ("gestion empresarial", "gestion de proyectos", "contable", "contabilidad",
                            "recursos humanos", "nominas"),
    "Administración": ("administracion", "administrativo", "administrativa", "recepcionista"),
    "Atención al cliente": ("atencion al cliente", "teleoperador", "teleoperadora", "call center",
                            "customer service"),
}  # fmt: skip

# Competencia -> variantes. La clave es el nombre que se muestra.
SKILLS: dict[str, tuple[str, ...]] = {
    "Excel": ("excel", "hojas de calculo"),
    "Word": ("word",),
    "Microsoft Office": ("microsoft office", "ms office", "paquete office", "ofimatica", "office 365"),
    "Outlook": ("outlook",),
    "PowerPoint": (
        "powerpoint",
        "power point",
    ),
    "Gestión documental": (
        "gestion documental",
        "gestion de documentacion",
        "control documental",
        "document control",
        "archivo de documentacion",
    ),
    "Atención telefónica": (
        "atencion telefonica",
        "gestion de llamadas",
        "recepcion de llamadas",
    ),
    "Gestión de citas": (
        "gestion de citas",
        "gestion de agenda",
        "gestion de agendas",
        "concertacion de citas",
    ),
    "Introducción de datos": (
        "introduccion de datos",
        "grabacion de datos",
        "data entry",
    ),
    "Conciliación de facturas": (
        "conciliacion de facturas",
        "conciliacion de albaranes",
        "cotejo de facturas",
    ),
    "VirtualBox": ("virtualbox",),
    "OpenVAS": (
        "openvas",
        "gvm",
    ),
    "Metasploit": ("metasploit",),
    "ContaPlus": ("contaplus",),
    "Nominaplus": ("nominaplus",),
    "Facturaplus": ("facturaplus",),
    "A3": ("a3", "a3nom", "a3con", "a3asesor", "a3erp"),
    "Sage": ("sage", "sage 50", "sage 200"),
    "SAP": ("sap",),
    "CRM": ("crm", "salesforce"),
    "Python": ("python",),
    "SQL": ("sql", "mysql", "postgresql", "postgres"),
    "HTML": ("html", "html5"),
    "CSS": ("css", "css3"),
    "JavaScript": ("javascript",),
    "TypeScript": ("typescript",),
    "React": ("react", "reactjs"),
    "Angular": ("angular",),
    "Java": ("java",),
    "PHP": ("php",),
    "C#": ("c#",),
    ".NET": (".net",),
    "FastAPI": ("fastapi",),
    "Django": ("django",),
    "Docker": ("docker",),
    "Kubernetes": ("kubernetes",),
    "Git": ("git", "github", "gitlab"),
    "Linux": ("linux",),
    "Windows": ("windows", "windows server"),
    "Active Directory": ("active directory", "directorio activo"),
    "AWS": ("aws", "amazon web services"),
    "Azure": ("azure",),
    "Kali Linux": ("kali", "kali linux"),
    "Nmap": ("nmap",),
    "Wireshark": ("wireshark",),
    "Nessus": ("nessus",),
    "Burp Suite": ("burp", "burp suite"),
    "Redes TCP/IP": ("redes informaticas", "redes lan", "administracion de redes", "tcp/ip"),
    "Ciberseguridad": ("ciberseguridad", "seguridad informatica"),
    "Power BI": ("power bi",),
    "Carnet de conducir": ("carnet de conducir", "permiso de conducir", "carnet b"),
}
# «Microsoft Office» se da por cubierto si el perfil incluye alguno de sus programas.
IMPLIED_BY: dict[str, tuple[str, ...]] = {"Microsoft Office": ("Excel", "Word")}

# Competencias de oficina: el resto de SKILLS son técnicas y sobran en un CV administrativo si nadie las pide.
OFFICE = {
    "Excel", "Word", "Microsoft Office", "Outlook", "PowerPoint", "Gestión documental", "Atención telefónica",
    "Gestión de citas", "Introducción de datos", "Conciliación de facturas", "ContaPlus", "Nominaplus", "Facturaplus",
    "A3", "Sage", "SAP", "CRM", "Power BI", "Windows", "Carnet de conducir",
}  # fmt: skip

LANGUAGES: dict[str, tuple[str, ...]] = {
    "Español": ("espanol", "castellano"),
    "Inglés": ("ingles", "english"),
    "Árabe": ("arabe",),
    "Alemán": ("aleman",),
    "Francés": ("frances",),
    "Italiano": ("italiano",),
    "Portugués": ("portugues",),
}

# Titulaciones concretas. Se exige la forma completa: «gestión administrativa» a secas suele ser una tarea.
DEGREES: dict[str, tuple[str, ...]] = {
    "DAM o DAW": ("dam", "daw", "desarrollo de aplicaciones web", "desarrollo de aplicaciones multiplataforma"),
    "Técnico en Gestión Administrativa": ("tecnico en gestion administrativa", "fp en gestion administrativa",
                                          "grado medio en gestion administrativa"),
    "Administración y Finanzas": ("administracion y finanzas",),
}  # fmt: skip
# Nivel -> (rango, variantes). Bachillerato y Grado Medio comparten rango.
EDUCATION_LEVELS: dict[str, tuple[int, tuple[str, ...]]] = {
    "ESO": (1, ("educacion secundaria", "graduado escolar", "graduado en eso", "titulo de la eso")),
    "Bachillerato": (2, ("bachillerato",)),
    "FP Grado Medio": (2, ("grado medio", "fp medio", "fp i", "cfgm", "ciclo formativo", "formacion profesional")),
    "FP Grado Superior": (3, ("grado superior", "fp superior", "fp ii", "cfgs", "ciclo superior")),
    "Grado universitario": (4, ("grado universitario", "titulacion universitaria", "licenciatura",
                                "ingenieria en", "ingenieria tecnica", "grado en")),
}  # fmt: skip

# Sectores cuya experiencia se considera afín.
FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"Administración", "Auxiliar administrativo", "Gestión empresarial"}),
    frozenset({"Informática", "Desarrollo Python", "Soporte técnico", "Ciberseguridad"}),
    frozenset({"Atención al cliente"}),
)

MADRID = (
    "Madrid", "Leganés", "Getafe", "Alcorcón", "Fuenlabrada", "Móstoles", "Parla", "Pinto", "Valdemoro",
    "Alcalá de Henares", "Torrejón de Ardoz", "Coslada", "San Fernando de Henares", "Rivas-Vaciamadrid",
    "Arganda del Rey", "Alcobendas", "San Sebastián de los Reyes", "Tres Cantos", "Colmenar Viejo",
    "Las Rozas", "Majadahonda", "Pozuelo de Alarcón", "Boadilla del Monte", "Villaviciosa de Odón",
    "Collado Villalba", "Galapagar", "Torrelodones", "Aranjuez", "Ciempozuelos", "Humanes de Madrid",
    "Griñón", "Arroyomolinos", "Navalcarnero", "Villanueva de la Cañada", "Villanueva del Pardillo",
    "Mejorada del Campo", "Algete", "San Martín de la Vega", "Paracuellos de Jarama", "Meco",
    "San Agustín del Guadalix", "Villalbilla", "Guadarrama", "Moralzarzal", "El Escorial",
    "San Lorenzo de El Escorial", "Daganzo de Arriba", "Velilla de San Antonio", "Loeches", "Brunete",
    "Moraleja de Enmedio", "Torrejón de la Calzada", "Cubas de la Sagra", "Serranillos del Valle",
    "Sevilla la Nueva", "El Álamo", "Chinchón", "Morata de Tajuña", "Ajalvir", "Cobeña",
)  # fmt: skip
OTHER_CITIES = (
    "Barcelona", "Valencia", "Sevilla", "Zaragoza", "Málaga", "Murcia", "Bilbao", "Alicante", "Córdoba",
    "Valladolid", "Vigo", "Gijón", "Granada", "A Coruña", "Vitoria", "Oviedo", "Pamplona", "Santander",
    "Toledo", "Guadalajara", "Salamanca", "Burgos", "Almería", "San Sebastián",
)  # fmt: skip


def normalize(text: str) -> str:
    """Minúsculas, sin tildes y con espacios simples. «ñ» pasa a «n», igual en ambos lados."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"\s+", " ", "".join(c for c in decomposed if not unicodedata.combining(c))).strip()


def has_term(normalized: str, term: str) -> bool:
    """Busca `term` como palabra completa: «java» no aparece en «javascript»."""
    return re.search(rf"(?<![\w#+]){re.escape(term)}(?![\w#+])", normalized) is not None


def find_all(text: str, vocabulary: dict[str, tuple[str, ...]]) -> list[str]:
    n = normalize(text)
    return [name for name, terms in vocabulary.items() if any(has_term(n, t) for t in terms)]


def find_locations(text: str) -> list[str]:
    """Municipios citados. Descarta los contenidos en otro más largo (San Sebastián de los Reyes)."""
    n = normalize(text)
    found = [p for p in (*MADRID, *OTHER_CITIES) if has_term(n, normalize(p))]
    return [p for p in found if not any(p != q and has_term(normalize(q), normalize(p)) for q in found)]


def is_madrid_region(location: str) -> bool:
    n = normalize(location)
    places = find_locations(location)
    return has_term(n, "comunidad de madrid") or any(p in MADRID for p in places)
