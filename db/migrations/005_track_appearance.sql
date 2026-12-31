-- Appearance belongs to a confirmed identity within a processing session.
ALTER TABLE object_tracks
    ADD COLUMN IF NOT EXISTS camera_id VARCHAR(50) REFERENCES cameras(camera_id) ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS video_id UUID REFERENCES videos(video_id) ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS best_crop_path TEXT,
    ADD COLUMN IF NOT EXISTS best_timestamp_sec DOUBLE PRECISION CHECK (best_timestamp_sec >= 0),
    ADD COLUMN IF NOT EXISTS carried_items TEXT[] NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS vlm_caption TEXT,
    ADD COLUMN IF NOT EXISTS visual_embedding VECTOR(512),
    ADD COLUMN IF NOT EXISTS caption_embedding VECTOR(384);

UPDATE object_tracks o SET camera_id = s.camera_id, video_id = s.video_id
FROM tracking_sessions s
WHERE o.session_id = s.session_id
  AND (o.camera_id IS DISTINCT FROM s.camera_id OR o.video_id IS DISTINCT FROM s.video_id);

CREATE INDEX IF NOT EXISTS idx_track_source ON object_tracks(video_id, camera_id);
CREATE INDEX IF NOT EXISTS idx_track_caption ON object_tracks
    USING gin (to_tsvector('english', coalesce(vlm_caption, '')));
CREATE INDEX IF NOT EXISTS idx_track_items ON object_tracks USING gin (carried_items);
CREATE INDEX IF NOT EXISTS idx_track_visual ON object_tracks USING hnsw (visual_embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_track_text ON object_tracks USING hnsw (caption_embedding vector_cosine_ops);

-- Future caption workers should consume only completed, current sessions.
CREATE OR REPLACE VIEW pending_track_captions AS
SELECT o.session_id, o.local_track_id, o.video_id, o.camera_id, o.class_name,
       o.best_crop_path, o.best_timestamp_sec, o.carried_items
FROM object_tracks o
JOIN (SELECT DISTINCT ON (video_id) video_id, session_id, status
      FROM processing_jobs ORDER BY video_id, created_at DESC, job_id DESC) j
  ON j.session_id = o.session_id AND j.video_id = o.video_id
WHERE j.status = 'completed' AND o.best_crop_path IS NOT NULL AND o.vlm_caption IS NULL;
