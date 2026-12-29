import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import account, ai, auth, dashboard, documents, jobs
from app import text as vocabulary
from app.config import get_settings
from app.db import Db
from app.models import STAGES

WEB = Path(__file__).resolve().parent.parent / "web"
MAX_BODY = 1_000_000
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
log = logging.getLogger("jobradar")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        entry |= getattr(record, "fields", {})
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    log.handlers, log.propagate = [handler], False
    log.setLevel(level)


settings = get_settings()
configure_logging(settings.log_level)
app = FastAPI(title="JOBRADAR", version="1.0.0", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts.split(","))


@app.middleware("http")
async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Límite de tamaño, cabeceras de seguridad y un registro por petición (sin cuerpo ni consulta)."""
    started, request_id = time.perf_counter(), uuid.uuid4().hex[:12]
    size = request.headers.get("content-length", "0")
    if "transfer-encoding" in request.headers or not size.isdigit() or int(size) > MAX_BODY:
        response: Response = JSONResponse({"detail": "Petición demasiado grande"}, 413)
    else:
        try:
            response = await call_next(request)
        except Exception:
            log.exception("error no controlado", extra={"fields": {"request_id": request_id}})
            response = JSONResponse({"detail": f"Error interno. Referencia: {request_id}"}, 500)
    is_api = request.url.path.startswith("/api/")
    response.headers.update(HEADERS)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store" if is_api else "no-cache"
    if is_api:
        ms = round((time.perf_counter() - started) * 1000, 1)
        fields = {"request_id": request_id, "method": request.method, "path": request.url.path,
                  "status": response.status_code, "ms": ms}  # fmt: skip
        log.info("request", extra={"fields": fields})
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """No devuelve los valores recibidos: podrían incluir la contraseña."""
    errors = [
        {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")}
        for e in exc.errors()
    ]
    return JSONResponse({"detail": "Revisa los datos", "errors": errors}, 422)


@app.get("/api/health", tags=["sistema"])
def health(db: Db) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/vocabulary", tags=["sistema"])
def get_vocabulary() -> dict[str, object]:
    """Listas para los formularios."""
    return {
        "stages": STAGES,
        "modalities": vocabulary.MODALITIES,
        "contracts": vocabulary.CONTRACTS,
        "workdays": vocabulary.WORKDAYS,
        "sectors": list(vocabulary.SECTORS),
        "locations": vocabulary.MADRID,
        "skills": list(vocabulary.SKILLS),
        "education_levels": list(vocabulary.EDUCATION_LEVELS),
        "degrees": list(vocabulary.DEGREES),
    }


for module in (auth, account, jobs, documents, ai, dashboard):
    app.include_router(module.router)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


app.mount("/", StaticFiles(directory=WEB), name="web")
