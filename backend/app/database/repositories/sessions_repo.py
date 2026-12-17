from __future__ import annotations

from typing import Any, Dict, Optional

from app.database.connection import db_transaction, get_connection


def create_tracking_session(camera_id: str, video_id: Optional[str] = None) -> Dict[str, Any]:
    """Create a fresh tracking session for a camera/video processing run."""
    sql = """
        INSERT INTO tracking_sessions (camera_id, video_id)
        VALUES (%s, %s::uuid)
        RETURNING session_id::text, camera_id, video_id::text, started_at, ended_at
    """
    with db_transaction() as conn:
        row = conn.execute(sql, (camera_id, video_id)).fetchone()
    assert row is not None
    return row


def end_tracking_session(session_id: str) -> Optional[Dict[str, Any]]:
    """Mark a tracking session as ended (used on completion, failure, or cancellation)."""
    sql = """
        UPDATE tracking_sessions
        SET ended_at = COALESCE(ended_at, CURRENT_TIMESTAMP)
        WHERE session_id = %s::uuid
        RETURNING session_id::text, camera_id, video_id::text, started_at, ended_at
    """
    with db_transaction() as conn:
        return conn.execute(sql, (session_id,)).fetchone()


def get_tracking_session(session_id: str) -> Optional[Dict[str, Any]]:
    sql = """
        SELECT session_id::text, camera_id, video_id::text, started_at, ended_at
        FROM tracking_sessions
        WHERE session_id = %s::uuid
    """
    with get_connection() as conn:
        return conn.execute(sql, (session_id,)).fetchone()
