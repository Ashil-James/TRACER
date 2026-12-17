from __future__ import annotations

import logging
from pathlib import Path

from app.core.config import Settings, get_settings
from app.database.connection import db_transaction

logger = logging.getLogger(__name__)


def apply_migrations(settings: Settings | None = None) -> list[str]:
    """Apply all SQL files in db/migrations ordered by filename."""
    cfg = settings or get_settings()
    migrations_dir: Path = cfg.migrations_path
    if not migrations_dir.exists():
        logger.warning("Migrations directory does not exist: %s", migrations_dir)
        return []

    sql_files = sorted(migrations_dir.glob("*.sql"))
    applied: list[str] = []
    for sql_file in sql_files:
        sql_text = sql_file.read_text(encoding="utf-8")
        if not sql_text.strip():
            continue
        with db_transaction() as conn:
            conn.execute(sql_text)
        applied.append(sql_file.name)
        logger.info("Applied migration: %s", sql_file.name)
    return applied
