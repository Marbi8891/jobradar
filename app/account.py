"""Perfil, preferencias, adaptaciones, exportación y borrado de la cuenta."""

from datetime import UTC, datetime
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.auth import COOKIE, CurrentUser, audit, limiter, verify_password
from app.config import get_settings
from app.db import Db
from app.jobs import rescore_all
from app.models import AccessibilityNeeds, Job, Preferences, Profile, ProfileItem
from app.schemas import (
    AccessibilityData,
    DocumentOut,
    JobDetail,
    PasswordIn,
    PreferencesData,
    ProfileData,
    ProfileItemIn,
)

router = APIRouter(prefix="/api", tags=["perfil y datos"])


def _fernet() -> Fernet:
    return Fernet(get_settings().encryption_key.get_secret_value())


def load_profile(db: Session, user_id: int) -> ProfileData:
    p = db.get_one(Profile, user_id)
    items = db.scalars(select(ProfileItem).where(ProfileItem.user_id == user_id).order_by(ProfileItem.id))
    return ProfileData(full_name=p.full_name, headline=p.headline, city=p.city, contact=p.contact, summary=p.summary,
                       items=[ProfileItemIn.model_validate(i) for i in items])  # fmt: skip


@router.get("/profile")
def get_profile(db: Db, user: CurrentUser) -> ProfileData:
    return load_profile(db, user.id)


@router.put("/profile")
def put_profile(data: ProfileData, db: Db, user: CurrentUser) -> dict[str, int]:
    """Sustituye el perfil completo y recalcula todas las ofertas."""
    profile = db.get_one(Profile, user.id)
    for name, value in data.model_dump(exclude={"items"}).items():
        setattr(profile, name, value)
    db.execute(delete(ProfileItem).where(ProfileItem.user_id == user.id))
    db.add_all([ProfileItem(user_id=user.id, **i.model_dump()) for i in data.items])
    rescored = rescore_all(db, user.id)
    db.commit()
    return {"rescored": rescored}


@router.get("/preferences")
def get_preferences(db: Db, user: CurrentUser) -> PreferencesData:
    return PreferencesData.model_validate(db.get_one(Preferences, user.id))


@router.put("/preferences")
def put_preferences(data: PreferencesData, db: Db, user: CurrentUser) -> dict[str, int]:
    prefs = db.get_one(Preferences, user.id)
    for name, value in data.model_dump().items():
        setattr(prefs, name, value)
    rescored = rescore_all(db, user.id)
    db.commit()
    return {"rescored": rescored}


def load_accessibility(db: Session, user_id: int) -> str:
    row = db.get(AccessibilityNeeds, user_id)
    if row is None:
        return ""
    try:
        return _fernet().decrypt(row.ciphertext).decode()
    except InvalidToken as exc:
        raise HTTPException(500, "No se puede descifrar: la clave de cifrado ha cambiado") from exc


@router.get("/accessibility")
def get_accessibility(db: Db, user: CurrentUser) -> AccessibilityData:
    return AccessibilityData(text=load_accessibility(db, user.id))


@router.put("/accessibility", status_code=204)
def put_accessibility(data: AccessibilityData, db: Db, user: CurrentUser) -> None:
    """Guarda el texto cifrado. Vacío, elimina el registro."""
    db.execute(delete(AccessibilityNeeds).where(AccessibilityNeeds.user_id == user.id))
    if data.text:
        db.add(AccessibilityNeeds(user_id=user.id, ciphertext=_fernet().encrypt(data.text.encode())))
    audit(db, user.id, "accessibility.updated")
    db.commit()


@router.get("/account/export")
def export_account(db: Db, user: CurrentUser) -> JSONResponse:
    """Todos los datos personales en JSON (derecho de portabilidad)."""
    jobs = db.scalars(
        select(Job).where(Job.user_id == user.id).order_by(Job.id)
        .options(selectinload(Job.requirements), selectinload(Job.events), selectinload(Job.documents))
    )  # fmt: skip
    payload: dict[str, Any] = {
        "exported_at": datetime.now(UTC),
        "account": {"email": user.email, "created_at": user.created_at},
        "profile": load_profile(db, user.id),
        "preferences": get_preferences(db, user),
        "accessibility": load_accessibility(db, user.id),
        "jobs": [
            {
                **JobDetail.model_validate(j).model_dump(),
                "documents": [DocumentOut.model_validate(d) for d in j.documents],
            }
            for j in jobs
        ],
    }
    audit(db, user.id, "account.exported")
    db.commit()
    return JSONResponse(
        jsonable_encoder(payload),
        headers={"Content-Disposition": 'attachment; filename="jobradar-datos.json"'},
    )


@router.post("/account/delete", status_code=204)
def delete_account(data: PasswordIn, response: Response, db: Db, user: CurrentUser) -> None:
    """Borra la cuenta y todos sus datos. No se puede deshacer."""
    key = f"password:{user.id}"
    limiter.check(key)
    if not verify_password(user, data.password):
        limiter.fail(key)
        raise HTTPException(400, "La contraseña no es correcta")
    audit(db, None, "account.deleted")
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
