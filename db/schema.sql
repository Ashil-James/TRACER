-- 1. Enable required extensions
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 2. Cameras Table
CREATE TABLE cameras (
    camera_id    VARCHAR(50) PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    location     VARCHAR(150) NOT NULL,
    rtsp_url     TEXT NOT NULL,
    zones_config JSONB,
    is_active    BOOLEAN DEFAULT TRUE,
    created_at   TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 3. Tracking Sessions Table (Prevents tracker ID collisions)
CREATE TABLE tracking_sessions (
    session_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    camera_id    VARCHAR(50) NOT NULL REFERENCES cameras(camera_id) ON DELETE CASCADE,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at     TIMESTAMPTZ
);

-- 4. Core Events Table (Hybrid Relational + Vector)
CREATE TABLE events (
    event_id          BIGSERIAL PRIMARY KEY,
    camera_id         VARCHAR(50) NOT NULL REFERENCES cameras(camera_id) ON DELETE CASCADE,
    session_id        UUID NOT NULL REFERENCES tracking_sessions(session_id) ON DELETE CASCADE,

    -- Tracking identifiers
    local_track_id    INTEGER NOT NULL,
    global_track_id   VARCHAR(150) GENERATED ALWAYS AS (
                          camera_id || ':' || session_id::text || ':' || local_track_id::text
                      ) STORED,

    -- Event metadata
    event_type        VARCHAR(50) NOT NULL CHECK (
                          event_type IN ('entry', 'exit', 'loitering', 'restricted_access', 'general_activity')
                      ),
    zone_name         VARCHAR(100) NOT NULL,
    start_timestamp   TIMESTAMPTZ NOT NULL,
    end_timestamp     TIMESTAMPTZ,

    -- AI vision outputs
    detected_objects  TEXT[] NOT NULL,
    confidence        REAL NOT NULL,
    vlm_caption       TEXT,

    -- Externalized media paths & Cloudinary references (never store raw video bytes in Postgres)
    snapshot_path                 TEXT NOT NULL,
    clip_path                     TEXT,
    snapshot_cloudinary_url       TEXT,
    snapshot_cloudinary_public_id TEXT,
    clip_cloudinary_url           TEXT,
    clip_cloudinary_public_id     TEXT,
    cloudinary_folder             TEXT,

    -- Vector embeddings (nullable so you can phase them in)
    visual_embedding  VECTOR(512),
    caption_embedding VECTOR(384)
);

-- 5. Multi-Index Strategy
-- Composite B-Tree for time, camera, and event-type filtering
CREATE INDEX idx_events_cam_type_time
    ON events (camera_id, event_type, start_timestamp DESC);

-- GIN index for fast YOLO array pre-filtering (e.g., 'bag' = ANY(detected_objects))
CREATE INDEX idx_events_detected_objects_gin
    ON events USING gin (detected_objects);

-- Full-text search GIN index on VLM captions (keyword fallback)
CREATE INDEX idx_events_caption_fts
    ON events USING gin (to_tsvector('english', coalesce(vlm_caption, '')));

-- HNSW vector indexes for sub-second cosine similarity search
CREATE INDEX idx_events_visual_hnsw
    ON events USING hnsw (visual_embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX idx_events_caption_hnsw
    ON events USING hnsw (caption_embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);