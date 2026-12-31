from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.database.connection import db_transaction, get_connection


def create_video_with_job(
    *,
    video_id: str,
    job_id: str,
    camera_id: str,
    title: str,
    original_filename: str,
    stored_filename: str,
    storage_path: str,
    mime_type: str,
    file_format: str,
    file_size_bytes: int,
    fps: float,
    duration_sec: float,
    width: int,
    height: int,
    frame_count: int,
    thumbnail_path: Optional[str],
    recorded_at: Optional[datetime],
    initial_status: str = "queued",
    cloudinary_url: Optional[str] = None,
    cloudinary_public_id: Optional[str] = None,
    cloudinary_folder: Optional[str] = None,
    thumbnail_cloudinary_url: Optional[str] = None,
    thumbnail_cloudinary_public_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Insert a video metadata record and initial processing job atomically."""
    insert_video_sql = """
        INSERT INTO videos (
            video_id, camera_id, title, original_filename, stored_filename,
            storage_path, mime_type, format, file_size_bytes,
            fps, duration_sec, width, height, frame_count,
            thumbnail_path, recorded_at,
            cloudinary_url, cloudinary_public_id, cloudinary_folder,
            thumbnail_cloudinary_url, thumbnail_cloudinary_public_id
        )
        VALUES (
            %s::uuid, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s,
            %s, %s, %s,
            %s, %s
        )
        RETURNING
            video_id::text, camera_id, title, original_filename, stored_filename,
            storage_path, mime_type, format, file_size_bytes,
            fps, duration_sec, width, height, frame_count,
            thumbnail_path, recorded_at, uploaded_at,
            cloudinary_url, cloudinary_public_id, cloudinary_folder,
            thumbnail_cloudinary_url, thumbnail_cloudinary_public_id
    """
    insert_job_sql = """
        INSERT INTO processing_jobs (
            job_id, video_id, camera_id, status, progress, frames_total
        )
        VALUES (%s::uuid, %s::uuid, %s, %s, 0.0, %s)
        RETURNING
            job_id::text, video_id::text, camera_id, session_id::text,
            status, progress, frames_total, frames_read, frames_selected,
            frames_skipped, events_detected, error_message,
            created_at, started_at, completed_at, updated_at
    """
    with db_transaction() as conn:
        video_row = conn.execute(
            insert_video_sql,
            (
                video_id,
                camera_id,
                title,
                original_filename,
                stored_filename,
                storage_path,
                mime_type,
                file_format,
                file_size_bytes,
                fps,
                duration_sec,
                width,
                height,
                frame_count,
                thumbnail_path,
                recorded_at,
                cloudinary_url,
                cloudinary_public_id,
                cloudinary_folder,
                thumbnail_cloudinary_url,
                thumbnail_cloudinary_public_id,
            ),
        ).fetchone()
        job_row = conn.execute(
            insert_job_sql,
            (job_id, video_id, camera_id, initial_status, frame_count),
        ).fetchone()

    assert video_row is not None and job_row is not None
    return {"video": video_row, "job": job_row}


_VIDEO_JOIN_SELECT = """
    SELECT
        v.video_id::text,
        v.camera_id,
        c.name AS camera_name,
        c.location AS location,
        v.title,
        v.original_filename,
        v.stored_filename,
        v.storage_path,
        v.mime_type,
        v.format,
        v.file_size_bytes,
        v.fps,
        v.duration_sec,
        v.width,
        v.height,
        v.frame_count,
        v.thumbnail_path,
        v.recorded_at,
        v.uploaded_at,
        v.cloudinary_url,
        v.cloudinary_public_id,
        v.cloudinary_folder,
        v.thumbnail_cloudinary_url,
        v.thumbnail_cloudinary_public_id,
        j.job_id::text AS job_id,
        j.session_id::text AS session_id,
        COALESCE(j.status, 'uploaded') AS status,
        COALESCE(j.progress, 0.0) AS progress,
        COALESCE(j.frames_total, v.frame_count) AS frames_total,
        COALESCE(j.frames_read, 0) AS frames_read,
        COALESCE(j.frames_selected, 0) AS frames_selected,
        COALESCE(j.frames_skipped, 0) AS frames_skipped,
        COALESCE(j.events_detected, 0) AS events_detected,
        tc.track_counts,
        j.coverage, j.error_message,
        j.started_at,
        j.completed_at,
        j.updated_at
    FROM videos v
    JOIN cameras c ON v.camera_id = c.camera_id
    LEFT JOIN LATERAL (
        SELECT *
        FROM processing_jobs pj
        WHERE pj.video_id = v.video_id
        ORDER BY pj.created_at DESC
        LIMIT 1
    ) j ON TRUE
    LEFT JOIN session_track_counts tc ON tc.session_id = j.session_id
"""


def list_videos(camera_id: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[Any] = []

    if camera_id and camera_id != "all":
        clauses.append("v.camera_id = %s")
        params.append(camera_id)
    if status and status != "all":
        clauses.append("j.status = %s")
        params.append(status.lower())

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = _VIDEO_JOIN_SELECT + where_sql + " ORDER BY v.uploaded_at DESC"

    with get_connection() as conn:
        return list(conn.execute(sql, tuple(params)).fetchall())


def get_video_by_id(video_id: str) -> Optional[Dict[str, Any]]:
    sql = _VIDEO_JOIN_SELECT + " WHERE v.video_id = %s::uuid"
    with get_connection() as conn:
        return conn.execute(sql, (video_id,)).fetchone()


def delete_video_by_id(video_id: str) -> Optional[Dict[str, Any]]:
    """
    Delete a video and its associated tracking sessions/events/jobs.
    Returns paths that should be removed from storage.
    """
    media_sql = """
        SELECT
            e.snapshot_path,
            e.crop_path,
            e.clip_path,
            e.snapshot_cloudinary_public_id,
            e.clip_cloudinary_public_id
        FROM events e
        JOIN tracking_sessions ts ON e.session_id = ts.session_id
        WHERE ts.video_id = %s::uuid
    """
    video_sql = """
        SELECT
            video_id::text,
            storage_path,
            thumbnail_path,
            cloudinary_public_id,
            thumbnail_cloudinary_public_id
        FROM videos
        WHERE video_id = %s::uuid
    """
    delete_sessions_sql = "DELETE FROM tracking_sessions WHERE video_id = %s::uuid"
    delete_video_sql = "DELETE FROM videos WHERE video_id = %s::uuid"

    with db_transaction() as conn:
        video_row = conn.execute(video_sql, (video_id,)).fetchone()
        if not video_row:
            return None
        event_media = list(conn.execute(media_sql, (video_id,)).fetchall())
        event_media.extend(conn.execute(
            """SELECT best_crop_path AS crop_path FROM object_tracks
               WHERE video_id = %s::uuid AND best_crop_path IS NOT NULL
               UNION ALL SELECT k->>'crop_path' FROM tracklets t JOIN tracking_sessions s USING(session_id)
               CROSS JOIN LATERAL jsonb_array_elements(t.keyframes) k WHERE s.video_id=%s::uuid""",
            (video_id, video_id),
        ).fetchall())
        conn.execute(delete_sessions_sql, (video_id,))
        conn.execute(delete_video_sql, (video_id,))

    return {
        "video": video_row,
        "event_media": event_media,
    }


def get_cloudinary_url_by_local_filename(category: str, filename: str) -> Optional[str]:
    """Look up a Cloudinary secure_url matching a stored local media filename."""
    suffix = f"%/{filename}"
    if category == "uploads":
        sql = "SELECT cloudinary_url AS url FROM videos WHERE stored_filename = %s LIMIT 1"
        params: tuple[Any, ...] = (filename,)
    elif category == "snapshots":
        sql = """
            SELECT url FROM (
                SELECT thumbnail_cloudinary_url AS url
                FROM videos
                WHERE thumbnail_path LIKE %s AND thumbnail_cloudinary_url IS NOT NULL
                UNION ALL
                SELECT snapshot_cloudinary_url AS url
                FROM events
                WHERE snapshot_path LIKE %s AND snapshot_cloudinary_url IS NOT NULL
            ) sub
            LIMIT 1
        """
        params = (suffix, suffix)
    elif category == "clips":
        sql = """
            SELECT clip_cloudinary_url AS url
            FROM events
            WHERE clip_path LIKE %s AND clip_cloudinary_url IS NOT NULL
            LIMIT 1
        """
        params = (suffix,)
    else:
        return None

    with get_connection() as conn:
        row = conn.execute(sql, params).fetchone()
    return row.get("url") if row else None
