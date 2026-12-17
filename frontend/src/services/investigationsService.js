import { apiClient, delay, isMockMode, syncApiClientConfig } from './apiClient'
import { ENDPOINTS } from './endpoints'
import { INITIAL_INVESTIGATIONS, MOCK_EVIDENCE } from '@/data/mockData'
import { retrieveMockEvidence } from '@/data/mockRetriever'

/**
 * Natural-language investigation queries & conversation history service.
 * Ready for FastAPI integration via Axios once backend contracts are finalized.
 */

export async function listInvestigations() {
  if (isMockMode()) {
    await delay(180)
    return { data: INITIAL_INVESTIGATIONS, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.investigations)
  return { data: response.data, source: 'api' }
}

export async function getInvestigationById(investigationId) {
  if (isMockMode()) {
    await delay(150)
    const found = INITIAL_INVESTIGATIONS.find((item) => item.id === investigationId)
    return { data: found || null, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.investigationById(investigationId))
  return { data: response.data, source: 'api' }
}

export async function sendInvestigationQuery({
  query,
  investigationId,
  cameraScope = 'all',
  crossCameraMode = false,
  eventType = 'all',
  evidencePool = MOCK_EVIDENCE,
}) {
  if (isMockMode()) {
    await delay(650)
    const result = retrieveMockEvidence(query, evidencePool, {
      cameraScope,
      crossCameraMode,
      eventType,
    })
    return {
      data: {
        investigation_id: investigationId,
        answer: result.text,
        evidence_ids: result.evidenceIds,
        status: result.status,
      },
      source: 'mock',
    }
  }

  syncApiClientConfig()
  const response = await apiClient.post(ENDPOINTS.query, {
    query,
    investigation_id: investigationId,
    camera_id: cameraScope === 'all' ? null : cameraScope,
    cross_camera_mode: crossCameraMode,
    event_type: eventType === 'all' ? null : eventType,
  })
  return { data: response.data, source: 'api' }
}

export async function renameInvestigation(investigationId, title) {
  if (isMockMode()) {
    await delay(140)
    return { data: { id: investigationId, title }, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.patch(ENDPOINTS.investigationById(investigationId), { title })
  return { data: response.data, source: 'api' }
}

export async function deleteInvestigation(investigationId) {
  if (isMockMode()) {
    await delay(140)
    return { data: { deleted: true, id: investigationId }, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.delete(ENDPOINTS.investigationById(investigationId))
  return { data: response.data, source: 'api' }
}
