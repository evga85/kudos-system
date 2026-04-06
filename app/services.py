from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy import and_, func
from sqlalchemy.orm import Session, joinedload

from app.models import Kudos, User


MESSAGE_MAX_LENGTH = 500
DUPLICATE_WINDOW_MINUTES = 10

SEED_USERS = [
    {"name": "Alice Johnson", "email": "alice.johnson@datacom.example", "role": "employee"},
    {"name": "Brian Patel", "email": "brian.patel@datacom.example", "role": "employee"},
    {"name": "Carla Nguyen", "email": "carla.nguyen@datacom.example", "role": "employee"},
    {"name": "Dana Smith", "email": "dana.smith@datacom.example", "role": "admin"},
]


def seed_users(db: Session) -> None:
    existing_user = db.query(User).first()
    if existing_user:
        return

    db.add_all(User(**user_data) for user_data in SEED_USERS)
    db.commit()


def get_active_user(db: Session, user_id: int) -> Optional[User]:
    return (
        db.query(User)
        .filter(User.id == user_id, User.is_active.is_(True))
        .one_or_none()
    )


def list_active_users(db: Session) -> List[User]:
    return db.query(User).filter(User.is_active.is_(True)).order_by(User.name).all()


def list_colleagues(db: Session, current_user: User) -> List[User]:
    return (
        db.query(User)
        .filter(User.is_active.is_(True), User.id != current_user.id)
        .order_by(User.name)
        .all()
    )


def _visible_filter():
    return and_(Kudos.is_visible.is_(True), Kudos.is_deleted.is_(False))


def get_recent_kudos(db: Session, limit: int = 10, offset: int = 0) -> List[Kudos]:
    return (
        db.query(Kudos)
        .options(joinedload(Kudos.giver), joinedload(Kudos.receiver))
        .filter(_visible_filter())
        .order_by(Kudos.created_at.desc(), Kudos.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def count_visible_kudos(db: Session) -> int:
    return db.query(func.count(Kudos.id)).filter(_visible_filter()).scalar()


def list_all_kudos_for_admin(
    db: Session, limit: int = 20, offset: int = 0
) -> List[Kudos]:
    return (
        db.query(Kudos)
        .options(
            joinedload(Kudos.giver),
            joinedload(Kudos.receiver),
            joinedload(Kudos.moderator),
        )
        .order_by(Kudos.created_at.desc(), Kudos.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def count_all_kudos(db: Session) -> int:
    return db.query(func.count(Kudos.id)).scalar()


def create_kudos(
    db: Session,
    giver: User,
    receiver_id: int,
    message: str,
) -> Kudos:
    cleaned_message = (message or "").strip()
    if not cleaned_message:
        raise ValueError("Kudos message is required.")
    if len(cleaned_message) > MESSAGE_MAX_LENGTH:
        raise ValueError(f"Kudos message must be {MESSAGE_MAX_LENGTH} characters or fewer.")
    if giver.id == receiver_id:
        raise ValueError("You cannot give kudos to yourself.")

    receiver = get_active_user(db, receiver_id)
    if receiver is None:
        raise ValueError("Selected colleague was not found.")

    duplicate_cutoff = datetime.now(timezone.utc) - timedelta(minutes=DUPLICATE_WINDOW_MINUTES)
    duplicate = (
        db.query(Kudos)
        .filter(
            and_(
                Kudos.giver_id == giver.id,
                Kudos.receiver_id == receiver.id,
                Kudos.message == cleaned_message,
                Kudos.created_at >= duplicate_cutoff,
                Kudos.is_deleted.is_(False),
            )
        )
        .first()
    )
    if duplicate:
        raise ValueError("This kudos message was already submitted recently.")

    kudos = Kudos(
        giver_id=giver.id,
        receiver_id=receiver.id,
        message=cleaned_message,
    )
    db.add(kudos)
    db.commit()
    db.refresh(kudos)
    return kudos


def _get_kudos_for_moderation(db: Session, kudos_id: int) -> Kudos:
    kudos = db.get(Kudos, kudos_id)
    if kudos is None:
        raise ValueError("Kudos message was not found.")
    return kudos


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def hide_kudos(db: Session, kudos_id: int, moderator: User, reason: str = "") -> Kudos:
    kudos = _get_kudos_for_moderation(db, kudos_id)
    kudos.is_visible = False
    kudos.moderated_by = moderator.id
    kudos.moderated_at = _now_utc()
    kudos.reason_for_moderation = reason.strip() or "Hidden by administrator."
    db.commit()
    db.refresh(kudos)
    return kudos


def unhide_kudos(db: Session, kudos_id: int, moderator: User) -> Kudos:
    kudos = _get_kudos_for_moderation(db, kudos_id)
    if not kudos.is_deleted:
        kudos.is_visible = True
    kudos.moderated_by = moderator.id
    kudos.moderated_at = _now_utc()
    kudos.reason_for_moderation = "Restored by administrator."
    db.commit()
    db.refresh(kudos)
    return kudos


def delete_kudos(db: Session, kudos_id: int, moderator: User, reason: str = "") -> Kudos:
    kudos = _get_kudos_for_moderation(db, kudos_id)
    kudos.is_deleted = True
    kudos.is_visible = False
    kudos.moderated_by = moderator.id
    kudos.moderated_at = _now_utc()
    kudos.reason_for_moderation = reason.strip() or "Deleted by administrator."
    db.commit()
    db.refresh(kudos)
    return kudos
