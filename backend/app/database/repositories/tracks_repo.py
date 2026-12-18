from __future__ import annotations

from psycopg.types.json import Jsonb

from app.database.connection import db_transaction, get_connection


def insert_track(
    session_id: str, track_id: int, class_name: str, samples: list[tuple[float, int, int, int, int]]
) -> None:
    with db_transaction() as conn:
        conn.execute(
            """
            INSERT INTO object_tracks
                (session_id, local_track_id, class_name, first_seen_sec, last_seen_sec, samples)
            VALUES (%s::uuid, %s, %s, %s, %s, %s)
            """,
            (session_id, track_id, class_name, samples[0][0], samples[-1][0], Jsonb(samples)),
        )


def list_tracks(session_id: str) -> list[dict]:
    with get_connection() as conn:
        return list(conn.execute(
            """
            SELECT local_track_id, class_name, first_seen_sec, last_seen_sec, samples
            FROM object_tracks
            WHERE session_id = %s::uuid
            ORDER BY local_track_id
            """,
            (session_id,),
        ).fetchall())
