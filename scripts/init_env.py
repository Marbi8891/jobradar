"""Crea .env con secretos aleatorios. No sobrescribe uno existente. Solo usa la biblioteca estándar."""

import base64
import secrets
from pathlib import Path

path = Path(__file__).resolve().parent.parent / ".env"
key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
try:
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(f"POSTGRES_PASSWORD={secrets.token_hex(24)}\nJOBRADAR_ENCRYPTION_KEY={key}\nJOBRADAR_PORT=8020\n")
    print("Creado .env. Guarda una copia en tu gestor de contraseñas.")
except FileExistsError:
    print(".env ya existe: no se ha cambiado nada.")
