import { apiClient, resolveMediaUrl } from './apiClient'
import { ENDPOINTS } from './endpoints'

/**
 * Retrieved CCTV evidence events service.
 * Aligns with /db/schema.sql `events` table shape and Pipeline A /api/events responses.
 */

export function normalizeEventRecord(raw) {
  if (!raw) return null
  return {
    ...raw,
    event_id: String(raw.event_id),
    video_id: raw.video_id ? String(raw.video_id) : null,
    camera_name: raw.camera_name || raw.camera_id,
    video_filename: raw.video_filename,
    detected_objects: Array.isArray(raw.detected_objects) ? raw.detected_objects : [],
    timestamp_sec:
      Number.isFinite(raw.timestamp_sec) && raw.timestamp_sec >= 0 ? raw.timestamp_sec : null,
    end_timestamp_sec: typeof raw.end_timestamp_sec === 'number' ? raw.end_timestamp_sec : null,
    crop_url: resolveMediaUrl(raw.crop_url),
    thumbnail_url: resolveMediaUrl(raw.thumbnail_url || raw.snapshot_url),
    snapshot_url: resolveMediaUrl(raw.snapshot_url || raw.thumbnail_url),
    clip_url: resolveMediaUrl(raw.clip_url),
    is_mock: Boolean(raw.is_mock),
  }
}

export async function listEvidence(filters = {}) {
  const params = { limit: 500, offset: filters.offset || 0 }
  if (filters.cameraId && filters.cameraId !== 'all') params.camera_id = filters.cameraId
  if (filters.eventType && filters.eventType !== 'all') params.event_type = filters.eventType
  if (filters.videoId) params.video_id = filters.videoId
  const response = await apiClient.get(ENDPOINTS.events, { params })
  const items = Array.isArray(response.data) ? response.data.map(normalizeEventRecord) : []
  return { data: items, source: 'api' }
}

export async function getEvidenceById(eventId) {
  const response = await apiClient.get(ENDPOINTS.eventById(eventId))
  return { data: normalizeEventRecord(response.data), source: 'api' }
}
