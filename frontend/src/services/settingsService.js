import { apiClient, syncApiClientConfig } from './apiClient'
import { ENDPOINTS } from './endpoints'

/**
 * Backend connectivity check helper for the Settings page.
 */
export async function checkBackendHealth(baseUrlOverride) {
  syncApiClientConfig()
  const url = baseUrlOverride?.trim()
    ? `${baseUrlOverride.replace(/\/+$/, '')}${ENDPOINTS.health}`
    : ENDPOINTS.health

  const response = await apiClient.get(url, { timeout: 5000 })
  return response.data
}
