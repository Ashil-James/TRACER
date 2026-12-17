from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_pool: ConnectionPool | None = None


def init_pool(settings: Settings | None = None) -> ConnectionPool:
    """Initialize the global psycopg3 connection pool."""
    global _pool
    if _pool is not None:
        return _pool

    cfg = settings or get_settings()
    _pool = ConnectionPool(
        conninfo=cfg.database_url,
        min_size=cfg.db_pool_min_size,
        max_size=cfg.db_pool_max_size,
        kwargs={"row_factory": dict_row},
        open=True,
    )
    logger.info("PostgreSQL connection pool initialized (min=%d, max=%d)", cfg.db_pool_min_size, cfg.db_pool_max_size)
    return _pool


def close_pool() -> None:
    """Close the global connection pool cleanly."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
        logger.info("PostgreSQL connection pool closed")


def get_pool() -> ConnectionPool:
    """Return the active pool, initializing lazily if needed."""
    if _pool is None:
        return init_pool()
    return _pool


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """Yield a connection from the pool without an explicit transaction wrapper."""
    pool = get_pool()
    with pool.connection() as conn:
        yield conn


@contextmanager
def db_transaction() -> Iterator[psycopg.Connection]:
    """Yield a pooled connection wrapped in an explicit commit/rollback transaction."""
    pool = get_pool()
    with pool.connection() as conn:
        try:
            with conn.transaction():
                yield conn
        except Exception:
            logger.exception("Database transaction failed; rolled back.")
            raise


def check_database_health() -> bool:
    """Run a lightweight SELECT 1 health probe against PostgreSQL."""
    with get_connection() as conn:
        row = conn.execute("SELECT 1 AS ok").fetchone()
        return bool(row and row.get("ok") == 1)
