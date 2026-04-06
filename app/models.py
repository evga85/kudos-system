from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    role = Column(String(20), nullable=False, default="employee")
    is_active = Column(Boolean, nullable=False, default=True)

    kudos_given = relationship(
        "Kudos",
        foreign_keys="Kudos.giver_id",
        back_populates="giver",
    )
    kudos_received = relationship(
        "Kudos",
        foreign_keys="Kudos.receiver_id",
        back_populates="receiver",
    )
    moderated_kudos = relationship(
        "Kudos",
        foreign_keys="Kudos.moderated_by",
        back_populates="moderator",
    )

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class Kudos(Base):
    __tablename__ = "kudos"

    id = Column(Integer, primary_key=True, index=True)
    giver_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    receiver_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utcnow, index=True)
    is_visible = Column(Boolean, nullable=False, default=True, index=True)
    is_deleted = Column(Boolean, nullable=False, default=False, index=True)
    moderated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    moderated_at = Column(DateTime, nullable=True)
    reason_for_moderation = Column(Text, nullable=True)

    giver = relationship(
        "User",
        foreign_keys=[giver_id],
        back_populates="kudos_given",
    )
    receiver = relationship(
        "User",
        foreign_keys=[receiver_id],
        back_populates="kudos_received",
    )
    moderator = relationship(
        "User",
        foreign_keys=[moderated_by],
        back_populates="moderated_kudos",
    )
