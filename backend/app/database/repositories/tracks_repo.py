from __future__ import annotations

from psycopg.types.json import Jsonb

from app.database.connection import db_transaction, get_connection


def insert_track(
    session_id: str, track_id: int, class_name: str, samples: list[tuple[float, int, int, int, int]],
    observations, keyframes,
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
        conn.execute(
            """INSERT INTO tracklets
               (session_id, segment_id, local_track_id, class_name, samples, observations, keyframes)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (session_id, track_id, track_id, class_name, Jsonb(samples), Jsonb(observations), Jsonb(keyframes)),
        )


def list_segments(session_id):
    with get_connection() as conn:
        return conn.execute(
            """SELECT segment_id, local_track_id, class_name, samples, observations, keyframes, link
               FROM tracklets WHERE session_id = %s ORDER BY segment_id""", (session_id,)
        ).fetchall()


def replay_segments(rows, excluded):
    """Rebuild the identity partition without mutating published tracks or their events."""
    links, source = {}, []
    for row in rows:
        key = row["segment_id"]
        source.append(dict(local_track_id=key, class_name=row["class_name"],
                           first_seen_sec=row["samples"][0][0], last_seen_sec=row["samples"][-1][0]))
        if key not in excluded and row["link"] and row["link"]["accepted"]:
            links[key] = row["link"]["target"]
    return confirmed_ids(source, {}, links)


def list_tracks(session_id: str) -> list[dict]:
    with get_connection() as conn:
        return list(conn.execute(
            """
            SELECT local_track_id, class_name, first_seen_sec, last_seen_sec, samples,
                   session_id::text, camera_id, video_id::text, best_crop_path,
                   best_timestamp_sec, carried_items, vlm_caption,
                   (SELECT jsonb_agg(view ORDER BY (view->>'seconds')::float)
                    FROM tracklets t CROSS JOIN LATERAL jsonb_array_elements(t.keyframes) AS view
                    WHERE t.session_id=o.session_id AND t.local_track_id=o.local_track_id) AS keyframes,
                   (SELECT jsonb_agg(jsonb_build_object('item_id', i.local_track_id,
                       'item_class', i.class_name, 'relation', r.relation, 'start_sec', r.start_sec,
                       'end_sec', r.end_sec, 'observations', r.observations) ORDER BY r.start_sec)
                    FROM object_relationships r
                    JOIN tracklets p ON p.session_id=r.session_id AND p.segment_id=r.person_segment
                    JOIN tracklets i ON i.session_id=r.session_id AND i.segment_id=r.item_segment
                    WHERE p.session_id=o.session_id AND p.local_track_id=o.local_track_id) AS relationships
            FROM object_tracks o
            WHERE session_id = %s::uuid
            ORDER BY local_track_id
            """,
            (session_id,),
        ).fetchall())


def confirmed_ids(rows, links, appearance=None):
    """Number people first, then other objects, in first appearance order."""
    groups = {}
    ends = {}
    mapping = {}
    for row in sorted(rows, key=lambda r: (r["class_name"] != "person", r["first_seen_sec"], r["local_track_id"])):
        key = row["local_track_id"]
        prior = links.get(key) if row["class_name"] == "person" else None
        prior = (appearance or {}).get(key, prior)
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
        decisions = evidence.decisions if evidence else {}
        mapping = confirmed_ids(rows, links, {k: v["target"] for k, v in decisions.items()})
        source = {r["local_track_id"]: r for r in rows}
        labels = {key: row["class_name"] for key, row in source.items()}
        with conn.cursor() as cursor:
            updates = []
            for key, dest in mapping.items():
                decision = decisions.get(key)
                if decision is None and key in links:
                    prior = source.get(links[key])
                    decision = dict(method="edge_return", target=links[key],
                                    gap_sec=source[key]["first_seen_sec"]-prior["last_seen_sec"] if prior else None)
                if decision:
                    decision = dict(decision, accepted=mapping.get(decision["target"]) == dest)
                updates.append((dest, Jsonb(decision) if decision else None, session_id, key))
            if updates:
                cursor.executemany("""UPDATE tracklets SET local_track_id=%s, link=%s
                    WHERE session_id=%s AND segment_id=%s""", updates)
            intervals = []
            for interval in evidence.intervals if evidence else ():
                person, item = interval["person_segment"], interval["item_segment"]
                if person not in mapping or item not in mapping:
                    continue
                intervals.append(dict(interval, session=session_id))
                if interval["relation"] == "moving_together":
                    evidence.items[person].add(labels[item])
            if intervals:
                cursor.executemany("""INSERT INTO object_relationships
                    (session_id, person_segment, item_segment, relation, start_sec, end_sec, observations)
                    VALUES (%(session)s, %(person_segment)s, %(item_segment)s, %(relation)s,
                            %(start_sec)s, %(end_sec)s, %(observations)s)""", intervals)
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
