import re
from dataclasses import asdict
from datetime import date
from typing import Annotated, Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Select, and_, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app import text as t
from app.ai import client_for, read_requirements
from app.auth import CurrentUser
from app.db import Db
from app.extract import extract
from app.models import Job, JobEvent, JobRequirement, Preferences, ProfileItem
from app.nlsearch import Filters, parse_query
from app.schemas import ExtractIn, JobDetail, JobIn, JobSummary, NoteIn, StageIn
from app.scoring import Offer, Prefs, evaluate

router = APIRouter(prefix="/api/jobs", tags=["ofertas"])
AUTO_STAGES = ("nueva", "pendiente", "recomendada")
SENT_STAGES = ("enviada", "entrevista", "segunda_fase", "oferta")
SIMILARITY = 0.55
TRACKING = re.compile(r"^(utm_|gclid|fbclid|trk|ref|origin|from)", re.IGNORECASE)
PAGE_SIZE = 24


def canonical_url(url: str | None) -> str | None:
    """Quita fragmento y parámetros de seguimiento, para reconocer la misma oferta."""
    if not url:
        return None
    parts = urlsplit(url)
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not TRACKING.match(k)))
    return urlunsplit(("https", parts.netloc.lower().removeprefix("www."), parts.path.rstrip("/"), query, ""))


def dedupe_key(data: JobIn) -> str:
    return t.normalize(f"{data.company} {data.title} {data.location}")


class Scorer:
    """Carga perfil y preferencias una vez y puntúa cualquier número de ofertas."""

    def __init__(self, db: Session, user_id: int) -> None:
        self.items = db.scalars(select(ProfileItem).where(ProfileItem.user_id == user_id)).all()
        p = db.get_one(Preferences, user_id)
        self.prefs = Prefs(p.locations, p.modalities, p.contracts, p.workdays, p.salary_min, p.weights)

    def apply(self, job: Job, requirements: list[JobRequirement]) -> None:
        offer = Offer(job.location, job.modality, job.contract, job.workday,
                      job.salary_max or job.salary_min, requirements)  # fmt: skip
        result = evaluate(offer, self.items, self.prefs)
        job.score, job.coverage, job.score_detail = result.score, result.coverage, result.as_dict()
        if not job.stage_manual:
            job.stage = {"sin_datos": "pendiente", "recomendada": "recomendada"}.get(result.verdict, "nueva")


def rescore_all(db: Session, user_id: int) -> int:
    """Se llama al cambiar el perfil o las preferencias."""
    db.flush()
    scorer = Scorer(db, user_id)
    jobs = db.scalars(select(Job).where(Job.user_id == user_id).options(selectinload(Job.requirements))).all()
    for job in jobs:
        scorer.apply(job, job.requirements)
    return len(jobs)


def get_job(db: Session, user_id: int, job_id: int) -> Job:
    job = db.scalar(
        select(Job)
        .where(Job.id == job_id, Job.user_id == user_id)
        .options(selectinload(Job.requirements), selectinload(Job.events))
        .execution_options(populate_existing=True)
    )
    if job is None:
        raise HTTPException(404, "Esta oferta no existe")
    return job


def find_duplicates(db: Session, user_id: int, data: JobIn, exclude: int | None = None) -> list[Job]:
    key = dedupe_key(data)
    similar = and_(Job.dedupe_key.op("%")(key), func.similarity(Job.dedupe_key, key) >= SIMILARITY)
    url = canonical_url(data.url)
    condition = or_(similar, Job.canonical_url == url) if url else similar
    query = select(Job).where(Job.user_id == user_id, condition)
    if exclude:
        query = query.where(Job.id != exclude)
    return list(db.scalars(query.order_by(func.similarity(Job.dedupe_key, key).desc()).limit(5)))


def fill(job: Job, data: JobIn) -> list[JobRequirement]:
    for name, value in data.model_dump(exclude={"requirements"}).items():
        setattr(job, name, value)
    job.canonical_url = canonical_url(data.url)
    job.dedupe_key = dedupe_key(data)[:400]
    return [JobRequirement(**r.model_dump()) for r in data.requirements]


class SearchOut(BaseModel):
    filters: Filters
    total: int
    page: int
    pages: int
    items: list[JobSummary]


def apply_filters(query: Select[Any], f: Filters) -> Select[Any]:
    if f.text:
        query = query.where(Job.search.op("@@")(func.websearch_to_tsquery("spanish", f.text)))
    if f.location:
        query = query.where(func.lower(Job.location).contains(f.location.lower(), autoescape=True))
    if f.region:
        in_region = [func.lower(Job.location).contains(p.lower(), autoescape=True) for p in t.MADRID]
        query = query.where(or_(*in_region))
    for column, value in ((Job.modality, f.modality), (Job.contract, f.contract), (Job.workday, f.workday)):
        if value:
            query = query.where(column == value)
    if f.salary_min:
        query = query.where(func.coalesce(Job.salary_max, Job.salary_min) >= f.salary_min)
    if f.no_experience or f.junior:
        limit = 0 if f.no_experience else 2
        too_much = exists().where(
            JobRequirement.job_id == Job.id, JobRequirement.kind == "experience",
            JobRequirement.mandatory, JobRequirement.years > limit,
        )  # fmt: skip
        query = query.where(~too_much)
    return query


ORDER = {
    "score": (Job.score.desc().nulls_last(), Job.id.desc()),
    "recent": (Job.id.desc(),),
    "closing": (Job.closes_at.asc().nulls_last(), Job.id.desc()),
}


@router.get("")
def search_jobs(
    db: Db,
    user: CurrentUser,
    q: Annotated[str, Query(max_length=300)] = "",
    stage: Annotated[str, Query(max_length=16)] = "",
    min_score: Annotated[int, Query(ge=0, le=100)] = 0,
    sort: Annotated[str, Query(pattern="^(score|recent|closing)$")] = "score",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
) -> SearchOut:
    """Busca en lenguaje natural entre las ofertas guardadas. Devuelve los filtros que ha entendido."""
    filters = parse_query(q)
    query = apply_filters(select(Job).where(Job.user_id == user.id), filters)
    if stage:
        query = query.where(Job.stage == stage)
    if min_score:
        query = query.where(Job.score >= min_score)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(*ORDER[sort]).limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE))
    return SearchOut(
        filters=filters, total=total, page=page, pages=max(1, -(-total // PAGE_SIZE)),
        items=[JobSummary.model_validate(j) for j in rows],
    )  # fmt: skip


@router.get("/board")
def board(db: Db, user: CurrentUser) -> list[JobSummary]:
    rows = db.scalars(
        select(Job).where(Job.user_id == user.id).order_by(Job.score.desc().nulls_last(), Job.id.desc()).limit(500)
    )
    return [JobSummary.model_validate(j) for j in rows]


@router.post("/extract")
def extract_offer(data: ExtractIn, db: Db, user: CurrentUser) -> dict[str, Any]:
    """Propone datos y requisitos a partir del texto. No guarda nada."""
    found = extract(data.title, data.description)
    result = found.as_dict()
    for requirement in result["requirements"]:
        requirement["origin"] = "rules"
    if data.use_ai:
        client = client_for(db, user.id, "extract")
        db.commit()  # libera la conexión mientras responde el modelo
        extra, discarded = read_requirements(client, data.title, data.description, found.requirements)
        result["requirements"] += [{**asdict(r), "origin": "ai"} for r in extra]
        result["discarded"] = discarded
    return result


@router.post("", status_code=201)
def create_job(data: JobIn, db: Db, user: CurrentUser, force: bool = False) -> JobDetail:
    """Guarda la oferta. Si parece repetida, responde 409 con las parecidas salvo `force=true`."""
    duplicates = find_duplicates(db, user.id, data)
    same_url = next((d for d in duplicates if d.canonical_url and d.canonical_url == canonical_url(data.url)), None)
    if same_url or (duplicates and not force):
        raise HTTPException(409, {
            "message": "Ya tienes guardada esta oferta" if same_url else "Ya tienes una oferta muy parecida",
            "can_force": same_url is None,
            "jobs": [{"id": d.id, "title": d.title, "company": d.company} for d in duplicates],
        })  # fmt: skip
    job = Job(user_id=user.id, stage_manual=False)
    requirements = fill(job, data)
    Scorer(db, user.id).apply(job, requirements)
    job.requirements = requirements
    job.events = [JobEvent(kind="created", to_stage=job.stage)]
    db.add(job)
    try:
        db.commit()
    except IntegrityError as exc:  # dos altas simultáneas de la misma URL
        raise HTTPException(409, "Ya tienes guardada esta oferta") from exc
    return JobDetail.model_validate(get_job(db, user.id, job.id))


@router.get("/{job_id}")
def read_job(job_id: int, db: Db, user: CurrentUser) -> JobDetail:
    return JobDetail.model_validate(get_job(db, user.id, job_id))


@router.put("/{job_id}")
def update_job(job_id: int, data: JobIn, db: Db, user: CurrentUser) -> JobDetail:
    job = get_job(db, user.id, job_id)
    job.requirements = fill(job, data)
    Scorer(db, user.id).apply(job, job.requirements)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "Otra oferta ya usa esta URL") from exc
    return JobDetail.model_validate(get_job(db, user.id, job_id))


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: int, db: Db, user: CurrentUser) -> None:
    db.delete(get_job(db, user.id, job_id))
    db.commit()


@router.post("/{job_id}/stage")
def move_job(job_id: int, data: StageIn, db: Db, user: CurrentUser) -> JobDetail:
    job = get_job(db, user.id, job_id)
    if job.stage != data.stage:
        job.events.append(JobEvent(kind="stage", from_stage=job.stage, to_stage=data.stage))
    job.stage, job.stage_manual = data.stage, True
    if data.applied_at:
        job.applied_at = data.applied_at
    elif data.stage in SENT_STAGES and job.applied_at is None:
        job.applied_at = date.today()
    db.commit()
    return JobDetail.model_validate(get_job(db, user.id, job_id))


@router.post("/{job_id}/notes", status_code=201)
def add_note(job_id: int, data: NoteIn, db: Db, user: CurrentUser) -> JobDetail:
    job = get_job(db, user.id, job_id)
    job.events.append(JobEvent(kind="note", text=data.text))
    db.commit()
    return JobDetail.model_validate(get_job(db, user.id, job_id))
