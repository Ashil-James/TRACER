-- ============================================================================
-- Migration 002: Cloudinary Media Storage Columns
-- Safe and idempotent; preserves all existing tables, rows, and local paths.
-- ============================================================================

-- 1. Videos table: store Cloudinary URL, public_id, folder, and thumbnail URL/public_id
ALTER TABLE videos
    ADD COLUMN IF NOT EXISTS cloudinary_url TEXT,
    ADD COLUMN IF NOT EXISTS cloudinary_public_id TEXT,
    ADD COLUMN IF NOT EXISTS cloudinary_folder TEXT,
    ADD COLUMN IF NOT EXISTS thumbnail_cloudinary_url TEXT,
    ADD COLUMN IF NOT EXISTS thumbnail_cloudinary_public_id TEXT;

-- 2. Events table: store Cloudinary URLs and public_ids for snapshots and clips
ALTER TABLE events
    ADD COLUMN IF NOT EXISTS snapshot_cloudinary_url TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_cloudinary_public_id TEXT,
    ADD COLUMN IF NOT EXISTS clip_cloudinary_url TEXT,
    ADD COLUMN IF NOT EXISTS clip_cloudinary_public_id TEXT,
    ADD COLUMN IF NOT EXISTS cloudinary_folder TEXT;

CREATE INDEX IF NOT EXISTS idx_videos_cloudinary_public_id
    ON videos (cloudinary_public_id)
    WHERE cloudinary_public_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_events_clip_cloudinary_public_id
    ON events (clip_cloudinary_public_id)
    WHERE clip_cloudinary_public_id IS NOT NULL;
