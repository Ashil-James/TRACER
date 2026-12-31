-- Immutable source segments survive renumbering of the display tracks.
CREATE TABLE IF NOT EXISTS tracklets (
    session_id UUID REFERENCES tracking_sessions ON DELETE CASCADE,
    segment_id INTEGER NOT NULL,
    local_track_id INTEGER NOT NULL,
    class_name TEXT NOT NULL,
    samples JSONB NOT NULL,
    observations JSONB NOT NULL,
    keyframes JSONB NOT NULL,
    link JSONB,
    PRIMARY KEY (session_id, segment_id)
);
CREATE TABLE IF NOT EXISTS object_relationships (
    session_id UUID NOT NULL,
    person_segment INTEGER NOT NULL,
    item_segment INTEGER NOT NULL,
    relation TEXT NOT NULL CHECK (relation IN ('near','moving_together')),
    start_sec DOUBLE PRECISION NOT NULL,
    end_sec DOUBLE PRECISION NOT NULL CHECK (end_sec >= start_sec),
    observations INTEGER NOT NULL,
    PRIMARY KEY(session_id, person_segment, item_segment, start_sec),
    FOREIGN KEY(session_id, person_segment) REFERENCES tracklets ON DELETE CASCADE,
    FOREIGN KEY(session_id, item_segment) REFERENCES tracklets ON DELETE CASCADE
);
ALTER TABLE events ADD COLUMN IF NOT EXISTS segment_id INTEGER,
    ADD COLUMN IF NOT EXISTS clip_start_sec DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS clip_end_sec DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS clip_truncated BOOLEAN;
ALTER TABLE processing_jobs ADD COLUMN IF NOT EXISTS coverage JSONB;

CREATE INDEX IF NOT EXISTS idx_tracklet_identity ON tracklets(session_id, local_track_id);
CREATE INDEX IF NOT EXISTS idx_relationship_item ON object_relationships(session_id, item_segment);
