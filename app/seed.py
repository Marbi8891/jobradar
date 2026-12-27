from sqlalchemy.orm import Session

from app.models import AiSettings, Preferences, Profile
from app.scoring import DEFAULT_WEIGHTS
from app.text import CONTRACTS, MODALITIES, SECTORS, WORKDAYS


def seed_user(db: Session, user_id: int) -> None:
    """Cuenta nueva: perfil vacío y preferencias amplias, todo editable."""
    db.add(AiSettings(user_id=user_id, provider="none", extract_model="", write_model="", external_consent=False))
    db.add(Profile(user_id=user_id))
    db.add(
        Preferences(
            user_id=user_id,
            locations=["Madrid"],
            modalities=list(MODALITIES),
            contracts=list(CONTRACTS),
            workdays=list(WORKDAYS),
            sectors=list(SECTORS),
            weights=DEFAULT_WEIGHTS,
        )
    )
