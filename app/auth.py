import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import Db
from app.models import AuditLog, User, UserSession
from app.schemas import Credentials, PasswordChange, SessionOut
from app.seed import seed_user

COOKIE = "jobradar_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
hasher = PasswordHasher()
# Hash de una contraseña aleatoria: iguala el tiempo de respuesta cuando el correo no existe.
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))
router = APIRouter(prefix="/api/auth", tags=["cuenta"])


class LoginLimiter:
    """Ventana deslizante en memoria. Suficiente para un único proceso."""

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        settings, now = get_settings(), time.monotonic()
        with self._lock:
            hits = self._failures[key]
            while hits and now - hits[0] > settings.login_window_seconds:
                hits.popleft()
            if len(hits) >= settings.login_max_attempts:
                wait = int(settings.login_window_seconds - (now - hits[0])) + 1
                raise HTTPException(429, f"Demasiados intentos. Espera {wait} segundos.",
                                    headers={"Retry-After": str(wait)})  # fmt: skip

    def fail(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


limiter = LoginLimiter()


def audit(db: Session, user_id: int | None, action: str) -> None:
    db.add(AuditLog(user_id=user_id, action=action))


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_password(user: User | None, password: str) -> bool:
    try:
        hasher.verify(user.password_hash if user else DUMMY_HASH, password)
    except VerificationError:
        return False
    return user is not None


def _load_session(request: Request, db: Session) -> UserSession | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    return db.scalar(
        select(UserSession).where(UserSession.token_hash == _hash(token), UserSession.expires_at > datetime.now(UTC))
    )


def current_user(request: Request, db: Db) -> User:
    session = _load_session(request, db)
    user = db.get(User, session.user_id) if session else None
    if session is None or user is None:
        raise HTTPException(401, "Inicia sesión para continuar")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(sent.encode(), session.csrf_token.encode()):
            raise HTTPException(403, "La sesión ha cambiado. Recarga la página.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def start_session(db: Session, response: Response, user: User) -> SessionOut:
    settings = get_settings()
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.execute(delete(UserSession).where(UserSession.expires_at < datetime.now(UTC)))
    expires = datetime.now(UTC) + timedelta(days=settings.session_days)
    db.add(UserSession(token_hash=_hash(token), user_id=user.id, csrf_token=csrf, expires_at=expires))
    response.set_cookie(COOKIE, token, max_age=settings.session_days * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="strict", path="/")  # fmt: skip
    return SessionOut(setup_needed=False, email=user.email, csrf_token=csrf)


@router.get("/session")
def get_session(request: Request, db: Db) -> SessionOut:
    """Estado de la sesión: sin cuenta, sin iniciar o iniciada."""
    session = _load_session(request, db)
    if session and (user := db.get(User, session.user_id)):
        return SessionOut(setup_needed=False, email=user.email, csrf_token=session.csrf_token)
    return SessionOut(setup_needed=not db.scalar(select(func.count(User.id))))


@router.post("/setup", status_code=201)
def setup(data: Credentials, response: Response, db: Db) -> SessionOut:
    """Crea la única cuenta. Después, el registro queda cerrado."""
    db.execute(text("LOCK TABLE users IN EXCLUSIVE MODE"))  # dos altas simultáneas no crean dos cuentas
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(403, "Ya existe una cuenta. El registro está cerrado.")
    user = User(email=data.email.lower(), password_hash=hasher.hash(data.password))
    db.add(user)
    db.flush()
    seed_user(db, user.id)
    audit(db, user.id, "account.created")
    result = start_session(db, response, user)
    db.commit()
    return result


@router.post("/login")
def login(data: Credentials, request: Request, response: Response, db: Db) -> SessionOut:
    key = request.client.host if request.client else "?"
    limiter.check(key)
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not verify_password(user, data.password) or user is None:
        limiter.fail(key)
        audit(db, None, "login.failed")
        db.commit()
        raise HTTPException(401, "Correo o contraseña incorrectos")
    limiter.reset(key)
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(data.password)
    audit(db, user.id, "login.ok")
    result = start_session(db, response, user)
    db.commit()
    return result


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db, user: CurrentUser) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == _hash(request.cookies[COOKIE])))
    db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/password")
def change_password(data: PasswordChange, response: Response, db: Db, user: CurrentUser) -> SessionOut:
    """Cambia la contraseña y cierra todas las demás sesiones."""
    key = f"password:{user.id}"
    limiter.check(key)
    if not verify_password(user, data.current):
        limiter.fail(key)
        raise HTTPException(400, "La contraseña actual no es correcta")
    user.password_hash = hasher.hash(data.new)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    audit(db, user.id, "password.changed")
    result = start_session(db, response, user)
    db.commit()
    return result
