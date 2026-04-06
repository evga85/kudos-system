from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker


DEFAULT_DATABASE_URL = "sqlite:///./kudos.db"

Base = declarative_base()

_engine = None
_SessionLocal = None


def _connect_args(database_url: str) -> dict:
    if database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


def configure_database(database_url: str = DEFAULT_DATABASE_URL) -> None:
    global _engine, _SessionLocal
    _engine = create_engine(
        database_url,
        connect_args=_connect_args(database_url),
        future=True,
    )
    _SessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=_engine,
        future=True,
    )


def get_session_factory() -> sessionmaker:
    if _SessionLocal is None:
        configure_database()
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def init_db(seed: bool = True) -> None:
    if _engine is None:
        configure_database()

    from app import models  # noqa: F401
    from app.services import seed_users

    Base.metadata.create_all(bind=_engine)
    if seed:
        db = get_session_factory()()
        try:
            seed_users(db)
        finally:
            db.close()
