"""SQLAlchemy engine + session.

The Program Cockpit persists in SQLite at ``backend/neupro_studio.db``. Pipeline
runs, the seeded NPU program (milestones / risks / KPIs), and bridge promotions
all live here.
"""
from __future__ import annotations

import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from config import settings

logger = logging.getLogger("neupro.database")

_engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},  # SQLite + FastAPI threadpool
    future=True,
)
SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


def get_db():
    """FastAPI dependency: yields a scoped session and closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables if they don't exist. Imports cockpit models so they register."""
    from cockpit import models  # noqa: F401  (registers tables on Base)

    Base.metadata.create_all(bind=_engine)
    logger.info("database initialized at %s", settings.database_url)
