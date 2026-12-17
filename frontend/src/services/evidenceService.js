import { apiClient, delay, isMockMode, resolveMediaUrl, syncApiClientConfig } from './apiClient'
import { ENDPOINTS } from './endpoints'
import { MOCK_EVIDENCE } from '@/data/mockData'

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
    video_filename: raw.video_filename || (raw.video_id ? `${raw.video_id}.mp4` : 'Seeded reference'),
    detected_objects: Array.isArray(raw.detected_objects) ? raw.detected_objects : [],
    timestamp_sec: typeof raw.timestamp_sec === 'number' ? raw.timestamp_sec : 0,
    end_timestamp_sec: typeof raw.end_timestamp_sec === 'number' ? raw.end_timestamp_sec : null,
    thumbnail_url: resolveMediaUrl(raw.thumbnail_url || raw.snapshot_url),
    snapshot_url: resolveMediaUrl(raw.snapshot_url || raw.thumbnail_url),
    clip_url: resolveMediaUrl(raw.clip_url),
    is_mock: Boolean(raw.is_mock),
  }
}

export async function listEvidence(filters = {}) {
  if (isMockMode()) {
    await delay(180)
    let results = [...MOCK_EVIDENCE]
    if (filters.cameraId && filters.cameraId !== 'all') {
      results = results.filter((item) => item.camera_id === filters.cameraId)
    }
    if (filters.eventType && filters.eventType !== 'all') {
      results = results.filter((item) => item.event_type === filters.eventType)
    }
    if (filters.videoId) {
      results = results.filter((item) => item.video_id === filters.videoId)
    }
    return { data: results, source: 'mock' }
  }

  syncApiClientConfig()
  const params = {}
  if (filters.cameraId && filters.cameraId !== 'all') params.camera_id = filters.cameraId
  if (filters.eventType && filters.eventType !== 'all') params.event_type = filters.eventType
  if (filters.videoId) params.video_id = filters.videoId
  const response = await apiClient.get(ENDPOINTS.events, { params })
  const items = Array.isArray(response.data) ? response.data.map(normalizeEventRecord) : []
  return { data: items, source: 'api' }
}

export async function getEvidenceById(eventId) {
  if (isMockMode()) {
    await delay(150)
    const found = MOCK_EVIDENCE.find((item) => String(item.event_id) === String(eventId))
    return { data: found || null, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.eventById(eventId))
  return { data: normalizeEventRecord(response.data), source: 'api' }
}
