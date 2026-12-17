-- ============================================================================
-- Migration 001: Pipeline A (Video Uploads, Processing Jobs, MP4-only Cameras)
-- Safe and idempotent; preserves all existing tables and seeded rows.
-- ============================================================================

-- 1. Allow cameras without a live RTSP stream (uploaded MP4 workflows)
ALTER TABLE cameras
    ALTER COLUMN rtsp_url DROP NOT NULL;

-- 2. Uploaded Pre-Recorded Videos Table
CREATE TABLE IF NOT EXISTS videos (
    video_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    camera_id         VARCHAR(50) NOT NULL REFERENCES cameras(camera_id) ON DELETE CASCADE,
    title             VARCHAR(200) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename   VARCHAR(255) NOT NULL UNIQUE,
    storage_path      TEXT NOT NULL,
    mime_type         VARCHAR(100) NOT NULL DEFAULT 'video/mp4',
    format            VARCHAR(20) NOT NULL DEFAULT 'MP4',
    file_size_bytes   BIGINT NOT NULL CHECK (file_size_bytes > 0),
    fps               REAL NOT NULL CHECK (fps > 0),
    duration_sec      REAL NOT NULL CHECK (duration_sec >= 0),
    width             INTEGER NOT NULL CHECK (width > 0),
    height            INTEGER NOT NULL CHECK (height > 0),
    frame_count       INTEGER NOT NULL CHECK (frame_count > 0),
    thumbnail_path    TEXT,
    recorded_at       TIMESTAMPTZ,
    uploaded_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_videos_camera_uploaded
    ON videos (camera_id, uploaded_at DESC);

-- 3. Processing Jobs Table (durable job state & progress)
CREATE TABLE IF NOT EXISTS processing_jobs (
    job_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_id         UUID NOT NULL REFERENCES videos(video_id) ON DELETE CASCADE,
    camera_id        VARCHAR(50) NOT NULL REFERENCES cameras(camera_id) ON DELETE CASCADE,
    session_id       UUID REFERENCES tracking_sessions(session_id) ON DELETE SET NULL,
    status           VARCHAR(20) NOT NULL CHECK (
                         status IN ('uploaded', 'queued', 'processing', 'completed', 'failed')
                     ),
    progress         REAL NOT NULL DEFAULT 0 CHECK (progress >= 0 AND progress <= 100),
    frames_total     INTEGER NOT NULL DEFAULT 0,
    frames_read      INTEGER NOT NULL DEFAULT 0,
    frames_selected  INTEGER NOT NULL DEFAULT 0,
    frames_skipped   INTEGER NOT NULL DEFAULT 0,
    events_detected  INTEGER NOT NULL DEFAULT 0,
    error_message    TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at       TIMESTAMPTZ,
    completed_at     TIMESTAMPTZ,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_processing_jobs_video
    ON processing_jobs (video_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_processing_jobs_status
    ON processing_jobs (status, created_at ASC);

-- 4. Link tracking_sessions back to uploaded video (nullable for existing RTSP/seed sessions)
ALTER TABLE tracking_sessions
    ADD COLUMN IF NOT EXISTS video_id UUID REFERENCES videos(video_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_tracking_sessions_video
    ON tracking_sessions (video_id);

-- 5. Store exact video-relative offsets (nullable for seed/RTSP events)
ALTER TABLE events
    ADD COLUMN IF NOT EXISTS video_offset_start_sec REAL,
    ADD COLUMN IF NOT EXISTS video_offset_end_sec   REAL;
