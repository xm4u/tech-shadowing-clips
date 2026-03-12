from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATABASE_URL, ensure_storage_dirs


ensure_storage_dirs()


class Base(DeclarativeBase):
    pass


connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def migrate_clip_columns(bind: Engine) -> None:
    if bind.dialect.name != "sqlite":
        return

    existing = {column["name"] for column in inspect(bind).get_columns("clips")}
    additions = {
        "shadowing_score": "FLOAT",
        "vocabulary_score": "FLOAT",
        "technical_score": "FLOAT",
        "completeness_score": "FLOAT",
        "category": "VARCHAR(20)",
        "is_recommended": "BOOLEAN NOT NULL DEFAULT 0",
    }
    with bind.begin() as connection:
        for name, definition in additions.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE clips ADD COLUMN {name} {definition}"))


def init_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    migrate_clip_columns(engine)
