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
                (session_id, local_track_id, class_name, first_seen_sec, last_seen_sec, samples,
                 camera_id, video_id)
            SELECT session_id, %s, %s, %s, %s, %s, camera_id, video_id
            FROM tracking_sessions WHERE session_id = %s::uuid
            ON CONFLICT (session_id, local_track_id) DO UPDATE
            SET last_seen_sec = EXCLUDED.last_seen_sec,
                samples = object_tracks.samples || EXCLUDED.samples
            WHERE object_tracks.last_seen_sec < EXCLUDED.first_seen_sec
            """,
            (track_id, class_name, samples[0][0], samples[-1][0], Jsonb(samples), session_id),
        )


def list_tracks(session_id: str) -> list[dict]:
    with get_connection() as conn:
        return list(conn.execute(
            """
            SELECT local_track_id, class_name, first_seen_sec, last_seen_sec, samples,
                   session_id::text, camera_id, video_id::text, best_crop_path,
                   best_timestamp_sec, carried_items, vlm_caption
            FROM object_tracks
            WHERE session_id = %s::uuid
            ORDER BY local_track_id
            """,
            (session_id,),
        ).fetchall())


def confirmed_ids(rows, links):
    """Number people first, then other objects, in first appearance order."""
    groups = {}
    ends = {}
    mapping = {}
    for row in sorted(rows, key=lambda r: (r["class_name"] != "person", r["first_seen_sec"], r["local_track_id"])):
        key = row["local_track_id"]
        prior = links.get(key) if row["class_name"] == "person" else None
        root = groups.get(prior)
        if root is None or ends[root] >= row["first_seen_sec"]:
            root = key
        groups[key] = root
        ends[root] = row["last_seen_sec"]
        mapping[key] = mapping[root] if root != key else len(ends)
    return mapping


def finalize_ids(session_id: str, links: dict[int, int], evidence=None) -> None:
    """Publish confirmed identities atomically, after all events have closed."""
    with db_transaction() as conn:
        rows = conn.execute(
            """SELECT local_track_id, class_name, first_seen_sec, last_seen_sec
               FROM object_tracks WHERE session_id = %s::uuid FOR UPDATE""", (session_id,)
        ).fetchall()
        mapping = confirmed_ids(rows, links)
        if any(k != v for k, v in mapping.items()):
            _renumber(conn, session_id, mapping)
        if evidence is not None:
            metadata = evidence.final_rows(mapping)
            if metadata:
                with conn.cursor() as cursor:
                    cursor.executemany(
                        """UPDATE object_tracks
                           SET best_crop_path = %s, best_timestamp_sec = %s, carried_items = %s::text[]
                           WHERE session_id = %s::uuid AND local_track_id = %s""",
                        [(path, seconds, items, session_id, key) for key, path, seconds, items in metadata],
                    )


def _renumber(conn, session_id, mapping):
    # Each destination is empty while the original positive keys are staged.
    conn.execute("UPDATE object_tracks SET local_track_id = -local_track_id WHERE session_id = %s::uuid",
                 (session_id,))
    pairs = (list(mapping), list(mapping.values()))
    conn.execute(
        """UPDATE events e SET local_track_id = ids.dest
           FROM unnest(%s::int[], %s::int[]) AS ids(src, dest)
           WHERE e.session_id = %s::uuid AND e.local_track_id = ids.src""", (*pairs, session_id))
    conn.execute(
        """WITH ids AS (SELECT * FROM unnest(%s::int[], %s::int[]) AS t(src, dest)),
           ranked AS (
               SELECT o.local_track_id, ids.dest,
                      row_number() OVER (PARTITION BY ids.dest ORDER BY o.first_seen_sec) AS rn
               FROM object_tracks o JOIN ids ON -o.local_track_id = ids.src
               WHERE o.session_id = %s::uuid
           )
           UPDATE object_tracks o SET local_track_id = r.dest
           FROM ranked r WHERE r.rn = 1 AND o.session_id = %s::uuid
               AND o.local_track_id = r.local_track_id""", (*pairs, session_id, session_id))
    # Only returning segments remain staged. Append ordered samples without
    # manufacturing observations in the gap.
    remaining = conn.execute(
        """SELECT local_track_id, samples, last_seen_sec FROM object_tracks
           WHERE session_id = %s::uuid AND local_track_id < 0 ORDER BY first_seen_sec""",
        (session_id,)).fetchall()
    for row in remaining:
        conn.execute(
            """UPDATE object_tracks SET samples = samples || %s, last_seen_sec = %s
               WHERE session_id = %s::uuid AND local_track_id = %s""",
            (Jsonb(row["samples"]), row["last_seen_sec"], session_id, mapping[-row["local_track_id"]]))
    conn.execute("DELETE FROM object_tracks WHERE session_id = %s::uuid AND local_track_id < 0",
                 (session_id,))
