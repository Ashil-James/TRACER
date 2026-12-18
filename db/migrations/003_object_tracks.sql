-- One subject per session-local ID, regardless of how many events it triggered.
CREATE TABLE IF NOT EXISTS object_tracks (
    session_id      UUID NOT NULL REFERENCES tracking_sessions(session_id) ON DELETE CASCADE,
    local_track_id  INTEGER NOT NULL,
    class_name      TEXT NOT NULL CHECK (class_name <> ''),
    first_seen_sec  REAL NOT NULL CHECK (first_seen_sec >= 0),
    last_seen_sec   REAL NOT NULL CHECK (last_seen_sec >= first_seen_sec),
    -- Ordered [video seconds, left, top, right, bottom] samples in source pixels.
    samples         JSONB NOT NULL CHECK (jsonb_array_length(samples) >= 2),
    PRIMARY KEY (session_id, local_track_id)
);

CREATE OR REPLACE VIEW session_track_counts AS
SELECT session_id, jsonb_object_agg(class_name, total) AS track_counts
FROM (
    SELECT session_id, class_name, COUNT(*) AS total
    FROM object_tracks
    GROUP BY session_id, class_name
) per_class
GROUP BY session_id;
