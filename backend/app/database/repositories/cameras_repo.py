from __future__ import annotations

from typing import Any, Dict, List, Optional
import json

from app.database.connection import db_transaction, get_connection


def list_cameras(active_only: bool = False) -> List[Dict[str, Any]]:
    query = """
        SELECT camera_id, name, location, rtsp_url, zones_config, is_active, created_at
        FROM cameras
    """
    if active_only:
        query += " WHERE is_active = TRUE"
    query += " ORDER BY created_at ASC, camera_id ASC"

    with get_connection() as conn:
        return list(conn.execute(query).fetchall())


def get_camera_by_id(camera_id: str) -> Optional[Dict[str, Any]]:
    query = """
        SELECT camera_id, name, location, rtsp_url, zones_config, is_active, created_at
        FROM cameras
        WHERE camera_id = %s
    """
    with get_connection() as conn:
        return conn.execute(query, (camera_id,)).fetchone()


def create_camera(
    camera_id: str,
    name: str,
    location: str,
    rtsp_url: Optional[str] = None,
    zones_config: Optional[Dict[str, Any]] = None,
    is_active: bool = True,
) -> Dict[str, Any]:
    query = """
        INSERT INTO cameras (camera_id, name, location, rtsp_url, zones_config, is_active)
        VALUES (%s, %s, %s, %s, %s::jsonb, %s)
        RETURNING camera_id, name, location, rtsp_url, zones_config, is_active, created_at
    """
    zones_json = json.dumps(zones_config) if zones_config is not None else None
    with db_transaction() as conn:
        row = conn.execute(
            query, (camera_id, name, location, rtsp_url, zones_json, is_active)
        ).fetchone()
    assert row is not None
    return row
