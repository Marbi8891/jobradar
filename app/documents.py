import difflib
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import compose, export
from app.account import load_profile
from app.ai import client_for
from app.auth import CurrentUser
from app.db import Db
from app.jobs import get_job
from app.models import Document, Job, ProfileItem
from app.review import ats_keywords, truth_warnings
from app.schemas import DocumentIn, DocumentOut, GenerateIn

router = APIRouter(prefix="/api", tags=["documentos"])
KINDS = {"cv": "CV", "letter": "Carta", "message": "Mensaje", "answer": "Respuesta"}
MEDIA = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
}


def _items(db: Session, user_id: int) -> list[ProfileItem]:
    return list(db.scalars(select(ProfileItem).where(ProfileItem.user_id == user_id).order_by(ProfileItem.id)))


def _get(db: Session, user_id: int, document_id: int) -> tuple[Document, Job]:
    row = db.execute(
        select(Document, Job)
        .join(Job, Job.id == Document.job_id)
        .where(Document.id == document_id, Job.user_id == user_id)
    ).first()
    if row is None:
        raise HTTPException(404, "Este documento no existe")
    return row[0], row[1]


@router.get("/jobs/{job_id}/documents")
def list_documents(job_id: int, db: Db, user: CurrentUser) -> list[DocumentOut]:
    get_job(db, user.id, job_id)
    rows = db.scalars(select(Document).where(Document.job_id == job_id).order_by(Document.id.desc()))
    return [DocumentOut.model_validate(d) for d in rows]


@router.post("/jobs/{job_id}/documents/generate", status_code=201)
def generate(job_id: int, data: GenerateIn, db: Db, user: CurrentUser) -> DocumentOut:
    """Crea un borrador con plantilla o con IA. Nunca se envía a nadie."""
    job = get_job(db, user.id, job_id)
    profile, items = load_profile(db, user.id), _items(db, user.id)
    model = ""
    if data.use_ai:
        client = client_for(db, user.id, "write")
        db.commit()  # libera la conexión mientras responde el modelo
        content, model = compose.write(client, data.kind, profile, items, job, data.question), client.model
        if data.kind == "cv":
            content = compose.build_cv(profile, items, job, content)
    elif data.kind == "cv":
        content = compose.build_cv(profile, items, job, profile.summary)
    else:
        content = compose.template(data.kind, profile, items, job)
    get_job(db, user.id, job_id)  # pudo borrarse mientras respondía el modelo
    document = Document(job_id=job_id, kind=data.kind, question=data.question, content=content,
                        origin="ai" if data.use_ai else "template", model=model)  # fmt: skip
    db.add(document)
    db.commit()
    return DocumentOut.model_validate(document)


@router.post("/jobs/{job_id}/documents", status_code=201)
def save_version(job_id: int, data: DocumentIn, db: Db, user: CurrentUser) -> DocumentOut:
    """Guarda el texto editado como versión nueva."""
    get_job(db, user.id, job_id)
    document = Document(job_id=job_id, origin="edited", model="", **data.model_dump())
    db.add(document)
    db.commit()
    return DocumentOut.model_validate(document)


@router.get("/documents/{document_id}/review")
def review(document_id: int, db: Db, user: CurrentUser) -> dict[str, Any]:
    """Afirmaciones sin respaldo, palabras clave ATS y diferencias con la versión anterior."""
    document, found = _get(db, user.id, document_id)
    job = get_job(db, user.id, found.id)
    profile, items = load_profile(db, user.id), _items(db, user.id)
    own = f"{profile.headline}\n{profile.summary}\n{profile.city}\n{profile.contact}"
    offer = "\n".join([job.title, job.description, *(r.name for r in job.requirements)])
    previous = db.scalar(
        select(Document)
        .where(Document.job_id == job.id, Document.kind == document.kind, Document.question == document.question,
               Document.id < document.id)
        .order_by(Document.id.desc()).limit(1)
    )  # fmt: skip
    diff = None
    if previous:
        lines = difflib.ndiff(previous.content.splitlines(), document.content.splitlines())
        diff = [{"change": line[0], "text": line[2:]} for line in lines if line[0] in "+-" and line[2:].strip()]
    return {
        "warnings": truth_warnings(document.content, items, own, offer, is_cv=document.kind == "cv"),
        "keywords": ats_keywords(document.content, items, job.requirements)
        if document.kind in ("cv", "letter")
        else [],
        "previous_id": previous.id if previous else None,
        "diff": diff,
    }


@router.get("/documents/{document_id}/export")
def export_document(document_id: int, format: Literal["pdf", "docx", "txt"], db: Db, user: CurrentUser) -> Response:
    document, job = _get(db, user.id, document_id)
    title = f"{KINDS[document.kind]}: {job.title}"
    if format == "txt":
        body = export.to_txt(document.content)
    else:
        body = (export.to_pdf if format == "pdf" else export.to_docx)(document.content, title)
    name = export.filename(KINDS[document.kind], job.company, job.title, format)
    return Response(body, media_type=MEDIA[format], headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: int, db: Db, user: CurrentUser) -> None:
    db.delete(_get(db, user.id, document_id)[0])
    db.commit()
