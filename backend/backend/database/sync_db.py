"""Shared synchronous SQLAlchemy session factory for Celery workers and scripts."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.common.enums import DataBaseType
from backend.core.conf import settings


def create_sync_database_url() -> URL:
    """Create a synchronous SQLAlchemy URL using PyMySQL or psycopg 3."""
    url = URL.create(
        drivername='mysql+pymysql' if DataBaseType.mysql == settings.DATABASE_TYPE else 'postgresql+psycopg',
        username=settings.DATABASE_USER,
        password=settings.DATABASE_PASSWORD,
        host=settings.DATABASE_HOST,
        port=settings.DATABASE_PORT,
        database=settings.DATABASE_SCHEMA,
    )
    if DataBaseType.mysql == settings.DATABASE_TYPE:
        url = url.update_query_dict({'charset': settings.DATABASE_CHARSET})
    return url


_sync_engine = None
_sync_session_factory = None


def get_sync_session_factory() -> sessionmaker:
    """Return lazily initialized synchronous session factory."""
    global _sync_engine, _sync_session_factory
    if _sync_session_factory is None:
        _sync_engine = create_engine(
            create_sync_database_url(),
            pool_size=5,
            max_overflow=10,
            pool_timeout=30,
            pool_recycle=3600,
            pool_pre_ping=True,
        )
        _sync_session_factory = sessionmaker(bind=_sync_engine, expire_on_commit=False)
    return _sync_session_factory


@contextmanager
def sync_db_session() -> Generator[Session, None, None]:
    """Context manager yielding a synchronous SQLAlchemy session."""
    session = get_sync_session_factory()()
    try:
        yield session
    finally:
        session.close()
