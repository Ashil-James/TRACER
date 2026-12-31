from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.database.connection import db_transaction, get_connection


def queue_reprocessing(video_id: str) -> Optional[Dict[str, Any]]:
    """Serialize retries for one upload and keep earlier sessions for audit."""
    with db_transaction() as conn:
        video = conn.execute(
            "SELECT video_id FROM videos WHERE video_id = %s::uuid FOR UPDATE", (video_id,)
        ).fetchone()
        if not video:
            return None
        return conn.execute(
            """
            INSERT INTO processing_jobs (video_id, camera_id, frames_total, status)
            SELECT v.video_id, v.camera_id, v.frame_count, 'queued'
            FROM videos v
            WHERE v.video_id = %s::uuid AND NOT EXISTS (
                SELECT 1 FROM processing_jobs j WHERE j.video_id = v.video_id
                AND j.status IN ('queued', 'processing')
            )
            RETURNING job_id::text, video_id::text, status, progress, frames_total
            """,
            (video_id,),
        ).fetchone()


def record_coverage(job_id, report):
    from psycopg.types.json import Jsonb
    with db_transaction() as conn:
        conn.execute("UPDATE processing_jobs SET coverage=%s WHERE job_id=%s", (Jsonb(report), job_id))


def get_latest_job_by_video_id(video_id: str) -> Optional[Dict[str, Any]]:
    sql = """
        SELECT
            job_id::text, video_id::text, camera_id, session_id::text,
            status, progress, coverage, frames_total, frames_read, frames_selected,
            frames_skipped, events_detected, error_message, tc.track_counts,
            created_at, started_at, completed_at, updated_at
        FROM processing_jobs
        LEFT JOIN session_track_counts tc USING (session_id)
        WHERE video_id = %s::uuid
        ORDER BY created_at DESC
        LIMIT 1
    """
    with get_connection() as conn:
        return conn.execute(sql, (video_id,)).fetchone()


def get_job_by_id(job_id: str) -> Optional[Dict[str, Any]]:
    sql = """
        SELECT
            job_id::text, video_id::text, camera_id, session_id::text,
            status, progress, coverage, frames_total, frames_read, frames_selected,
            frames_skipped, events_detected, error_message,
            created_at, started_at, completed_at, updated_at
        FROM processing_jobs
        WHERE job_id = %s::uuid
    """
    with get_connection() as conn:
        return conn.execute(sql, (job_id,)).fetchone()


def mark_job_processing(job_id: str, session_id: str, frames_total: int) -> None:
    sql = """
        UPDATE processing_jobs
        SET status = 'processing',
            session_id = %s::uuid,
            frames_total = %s,
            progress = 0.0,
            started_at = CURRENT_TIMESTAMP,
            updated_at = CURRENT_TIMESTAMP,
            error_message = NULL
        WHERE job_id = %s::uuid
    """
    with db_transaction() as conn:
        conn.execute(sql, (session_id, frames_total, job_id))


def update_job_progress(
    job_id: str,
    *,
    progress: float,
    frames_read: int,
    frames_selected: int,
    frames_skipped: int,
    events_detected: int,
) -> None:
    clamped = max(0.0, min(99.5, float(progress)))
    sql = """
        UPDATE processing_jobs
        SET progress = %s,
            frames_read = %s,
            frames_selected = %s,
            frames_skipped = %s,
            events_detected = %s,
            updated_at = CURRENT_TIMESTAMP
        WHERE job_id = %s::uuid
    """
    with db_transaction() as conn:
        conn.execute(
            sql,
            (
                clamped,
                frames_read,
                frames_selected,
                frames_skipped,
                events_detected,
                job_id,
            ),
        )


def mark_job_completed(
    job_id: str,
    *,
    frames_read: int,
    frames_selected: int,
    frames_skipped: int,
    events_detected: int,
) -> None:
    sql = """
        UPDATE processing_jobs
        SET status = 'completed',
            progress = 100.0,
            frames_read = %s,
            frames_selected = %s,
            frames_skipped = %s,
            events_detected = %s,
            completed_at = CURRENT_TIMESTAMP,
            updated_at = CURRENT_TIMESTAMP
        WHERE job_id = %s::uuid
    """
    with db_transaction() as conn:
        conn.execute(
            sql,
            (frames_read, frames_selected, frames_skipped, events_detected, job_id),
        )


def mark_job_failed(
    job_id: str,
    error_message: str,
    *,
    frames_read: int = 0,
    frames_selected: int = 0,
    frames_skipped: int = 0,
    events_detected: int = 0,
) -> None:
    sql = """
        UPDATE processing_jobs
        SET status = 'failed',
            error_message = %s,
            frames_read = %s,
            frames_selected = %s,
            frames_skipped = %s,
            events_detected = %s,
            completed_at = CURRENT_TIMESTAMP,
            updated_at = CURRENT_TIMESTAMP
        WHERE job_id = %s::uuid
    """
    with db_transaction() as conn:
        conn.execute(
            sql,
            (
                error_message[:2000],
                frames_read,
                frames_selected,
                frames_skipped,
                events_detected,
                job_id,
            ),
        )


def recover_interrupted_jobs() -> List[Dict[str, Any]]:
    """
    On worker startup, fail any stale 'processing' jobs from an abrupt shutdown
    (closing their open tracking sessions) and return remaining 'queued' jobs.
    """
    fail_stale_sessions_sql = """
        UPDATE tracking_sessions ts
        SET ended_at = CURRENT_TIMESTAMP
        FROM processing_jobs pj
        WHERE pj.session_id = ts.session_id
          AND pj.status = 'processing'
          AND ts.ended_at IS NULL
    """
    fail_stale_jobs_sql = """
        UPDATE processing_jobs
        SET status = 'failed',
            error_message = 'Processing interrupted because the backend worker restarted.',
            completed_at = CURRENT_TIMESTAMP,
            updated_at = CURRENT_TIMESTAMP
        WHERE status = 'processing'
    """
    queued_sql = """
        SELECT job_id::text, video_id::text, camera_id
        FROM processing_jobs
        WHERE status = 'queued'
        ORDER BY created_at ASC
    """
    with db_transaction() as conn:
        conn.execute(fail_stale_sessions_sql)
        conn.execute(fail_stale_jobs_sql)
        return list(conn.execute(queued_sql).fetchall())
