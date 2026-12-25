from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings

# Connections on top of the read bulkhead, so that busy reads can never starve the flush worker.
_WRITER_CONNECTIONS = 2


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_size=settings.db_max_concurrency + _WRITER_CONNECTIONS,
        max_overflow=0,
        pool_timeout=settings.db_pool_timeout_seconds,           # wait at most this long for a free connection
        pool_recycle=1800,                                        # do not reuse connections older than 30 min
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},  # bound TCP connect / auth
    )


@lru_cache(maxsize=1)
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def get_session() -> Iterator[Session]:
    session = _session_factory()()
    try:
        yield session
    finally:
        session.close()
