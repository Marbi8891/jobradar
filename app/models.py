from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

STAGES = (
    "nueva", "pendiente", "recomendada", "preparando", "enviada",
    "entrevista", "segunda_fase", "oferta", "rechazada", "descartada",
)  # fmt: skip
TS = DateTime(timezone=True)


def user_fk(**kw: Any) -> Any:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class UserSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = user_fk(index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(TS)


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[int] = user_fk(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160), default="")
    headline: Mapped[str] = mapped_column(String(200), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    contact: Mapped[str] = mapped_column(String(300), default="", server_default="")
    summary: Mapped[str] = mapped_column(Text, default="")


class ProfileItem(Base):
    __tablename__ = "profile_items"
    __table_args__ = (CheckConstraint("kind IN ('education','experience','skill','language')", name="kind"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=True)
    kind: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(160))
    level: Mapped[str] = mapped_column(String(40), default="")
    years: Mapped[float | None] = mapped_column(Numeric(4, 1, asdecimal=False))
    completed: Mapped[bool] = mapped_column(Boolean, default=True)  # False: formación en curso
    detail: Mapped[str] = mapped_column(Text, default="")


class Preferences(Base):
    __tablename__ = "preferences"
    user_id: Mapped[int] = user_fk(primary_key=True)
    locations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    modalities: Mapped[list[str]] = mapped_column(JSONB, default=list)
    contracts: Mapped[list[str]] = mapped_column(JSONB, default=list)
    workdays: Mapped[list[str]] = mapped_column(JSONB, default=list)
    sectors: Mapped[list[str]] = mapped_column(JSONB, default=list)
    salary_min: Mapped[int | None] = mapped_column(Integer)
    weights: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict)


class AiSettings(Base):
    __tablename__ = "ai_settings"
    user_id: Mapped[int] = user_fk(primary_key=True)
    provider: Mapped[str] = mapped_column(String(12), default="none")
    extract_model: Mapped[str] = mapped_column(String(120), default="")
    write_model: Mapped[str] = mapped_column(String(120), default="")
    # Autorización expresa para enviar datos del perfil a un proveedor externo.
    external_consent: Mapped[bool] = mapped_column(Boolean, default=False)


class AccessibilityNeeds(Base):
    """Dato especialmente protegido: solo se guarda cifrado y ningún otro módulo lo lee."""

    __tablename__ = "accessibility_needs"
    user_id: Mapped[int] = user_fk(primary_key=True)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("stage IN (" + ",".join(f"'{s}'" for s in STAGES) + ")", name="stage"),
        UniqueConstraint("user_id", "canonical_url", name="uq_jobs_url"),
        Index("ix_jobs_user_stage", "user_id", "stage"),
        Index("ix_jobs_search", "search", postgresql_using="gin"),
        Index("ix_jobs_dedupe", "dedupe_key", postgresql_using="gin",
              postgresql_ops={"dedupe_key": "gin_trgm_ops"}),
    )  # fmt: skip
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    title: Mapped[str] = mapped_column(String(200))
    company: Mapped[str] = mapped_column(String(160), default="")
    location: Mapped[str] = mapped_column(String(120), default="")
    modality: Mapped[str | None] = mapped_column(String(12))
    contract: Mapped[str | None] = mapped_column(String(12))
    workday: Mapped[str | None] = mapped_column(String(12))
    sector: Mapped[str | None] = mapped_column(String(40))
    salary_min: Mapped[int | None] = mapped_column(Integer)
    salary_max: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(40), default="manual")
    url: Mapped[str | None] = mapped_column(String(2000))
    canonical_url: Mapped[str | None] = mapped_column(String(2000))
    dedupe_key: Mapped[str] = mapped_column(String(400), default="")
    closes_at: Mapped[date | None] = mapped_column(Date)
    stage: Mapped[str] = mapped_column(String(16), default="nueva")
    # Si el usuario mueve la oferta, el recálculo ya no cambia su estado.
    stage_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    applied_at: Mapped[date | None] = mapped_column(Date)
    score: Mapped[int | None] = mapped_column(Integer)
    coverage: Mapped[int] = mapped_column(Integer, default=0)
    score_detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())
    search: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('spanish', title), 'A') || "
            "setweight(to_tsvector('spanish', company || ' ' || coalesce(sector, '')), 'B') || "
            "to_tsvector('spanish', description)",
            persisted=True,
        ),
        deferred=True,
    )
    requirements: Mapped[list["JobRequirement"]] = relationship(
        cascade="all, delete-orphan", order_by="JobRequirement.id", lazy="raise"
    )
    events: Mapped[list["JobEvent"]] = relationship(
        cascade="all, delete-orphan", order_by="JobEvent.id.desc()", lazy="raise"
    )
    documents: Mapped[list["Document"]] = relationship(
        cascade="all, delete-orphan", order_by="Document.id.desc()", lazy="raise", passive_deletes=True
    )


class JobRequirement(Base):
    __tablename__ = "job_requirements"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(160))
    level: Mapped[str] = mapped_column(String(40), default="")
    years: Mapped[float | None] = mapped_column(Numeric(4, 1, asdecimal=False))
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    blocking: Mapped[bool] = mapped_column(Boolean, default=False)


class JobEvent(Base):
    """Historial: solo se insertan filas."""

    __tablename__ = "job_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # created | stage | note
    from_stage: Mapped[str | None] = mapped_column(String(16))
    to_stage: Mapped[str | None] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class Document(Base):
    """Cada guardado es una versión nueva: nunca se sobrescribe un texto."""

    __tablename__ = "documents"
    __table_args__ = (CheckConstraint("kind IN ('cv','letter','message','answer')", name="doc_kind"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    question: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(12))  # template | ai | edited
    model: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class AuditLog(Base):
    """Acciones sensibles, sin datos personales en el texto."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
