from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, select

from app.auth import CurrentUser
from app.db import Db
from app.models import Job, JobEvent

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
RESPONSE_STAGES = ("entrevista", "segunda_fase", "oferta", "rechazada")
WEEKS = 8
NO_ANSWER_DAYS = 14


@router.get("")
def dashboard(db: Db, user: CurrentUser) -> dict[str, Any]:
    mine = Job.user_id == user.id
    rows = db.execute(select(Job.stage, func.count()).where(mine).group_by(Job.stage))
    stages: dict[str, int] = {stage: count for stage, count in rows}

    def grouped(column: Any) -> list[dict[str, Any]]:
        label = func.coalesce(func.nullif(column, ""), "Sin indicar")
        rows = db.execute(
            select(label, func.count(), func.round(func.avg(Job.score)))
            .where(mine).group_by(label).order_by(func.count().desc(), label).limit(8)
        )  # fmt: skip
        return [{"label": a, "count": n, "score": int(s) if s is not None else None} for a, n, s in rows]

    today = date.today()
    monday = today - timedelta(days=today.weekday())
    weeks = [monday - timedelta(weeks=i) for i in range(WEEKS - 1, -1, -1)]
    week = func.date_trunc("week", Job.applied_at)
    sent_rows = db.execute(select(week, func.count()).where(mine, Job.applied_at >= weeks[0]).group_by(week))
    per_week = {w.date(): n for w, n in sent_rows}

    # Una respuesta es haber llegado alguna vez a entrevista, oferta o rechazo tras enviar.
    sent = db.scalar(select(func.count()).where(mine, Job.applied_at.is_not(None))) or 0
    answered = db.scalar(
        select(func.count(func.distinct(Job.id))).join(JobEvent, JobEvent.job_id == Job.id)
        .where(mine, Job.applied_at.is_not(None), JobEvent.to_stage.in_(RESPONSE_STAGES))
    ) or 0  # fmt: skip

    brief = (Job.id, Job.title, Job.company)
    closing = db.execute(
        select(*brief, Job.closes_at)
        .where(mine, Job.closes_at.between(today, today + timedelta(days=7)),
               Job.stage.in_(("nueva", "pendiente", "recomendada", "preparando")))
        .order_by(Job.closes_at).limit(5)
    )  # fmt: skip
    waiting = db.execute(
        select(*brief, Job.applied_at)
        .where(mine, Job.stage == "enviada", Job.applied_at <= today - timedelta(days=NO_ANSWER_DAYS))
        .order_by(Job.applied_at).limit(5)
    )  # fmt: skip
    best = db.execute(
        select(*brief, Job.score).where(mine, Job.stage == "recomendada").order_by(Job.score.desc()).limit(5)
    )
    compatible = db.scalar(select(func.count()).where(mine, Job.score >= 75)) or 0
    average = db.scalar(select(func.round(func.avg(Job.score))).where(mine))
    return {
        "total": sum(stages.values()),
        "stages": stages,
        "compatible": compatible,
        "average_score": int(average) if average is not None else None,
        "by_sector": grouped(Job.sector),
        "by_location": grouped(Job.location),
        "sent_per_week": [{"week": w, "count": per_week.get(w, 0)} for w in weeks],
        "sent": sent,
        "answered": answered,
        "closing": [r._asdict() for r in closing],
        "waiting": [r._asdict() for r in waiting],
        "best": [r._asdict() for r in best],
    }
