import { apiClient, delay, isMockMode, syncApiClientConfig } from './apiClient'
import { ENDPOINTS } from './endpoints'
import { MOCK_EVIDENCE } from '@/data/mockData'

/**
 * Retrieved CCTV evidence events service.
 * Aligns with /db/schema.sql `events` table shape.
 */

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
  const response = await apiClient.get(ENDPOINTS.evidence, { params: filters })
  return { data: response.data, source: 'api' }
}

export async function getEvidenceById(eventId) {
  if (isMockMode()) {
    await delay(150)
    const found = MOCK_EVIDENCE.find((item) => item.event_id === eventId)
    return { data: found || null, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.evidenceById(eventId))
  return { data: response.data, source: 'api' }
}
