import axios from 'axios'
import { API_CONFIG } from './endpoints'

/**
 * Shared Axios instance for all future FastAPI backend calls.
 * Centralizes baseURL, timeout, headers, and normalized error handling.
 */
export const apiClient = axios.create({
  baseURL: API_CONFIG.baseURL,
  timeout: API_CONFIG.timeoutMs,
  headers: {
    Accept: 'application/json',
  },
})

apiClient.interceptors.request.use(
  (config) => {
    // Hook for future auth token injection when authentication is added:
    // const token = localStorage.getItem('tracer_token')
    // if (token) config.headers.Authorization = `Bearer ${token}`
    return config
  },
  (error) => Promise.reject(error)
)

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const normalized = new Error(
      error.response?.data?.detail ||
        error.response?.data?.message ||
        (error.code === 'ECONNABORTED'
          ? 'Request timed out while contacting the T.R.A.C.E.R. backend.'
          : error.message || 'Unable to reach the T.R.A.C.E.R. backend.')
    )
    normalized.status = error.response?.status ?? null
    normalized.originalError = error
    return Promise.reject(normalized)
  }
)

export function isMockMode() {
  try {
    const override = window.localStorage.getItem('tracer_use_mock_data')
    if (override === 'true') return true
    if (override === 'false') return false
  } catch {
    // Ignore storage access issues
  }
  return API_CONFIG.useMockData
}

export function getActiveBaseURL() {
  try {
    const custom = window.localStorage.getItem('tracer_api_base_url')
    if (custom && custom.trim()) return custom.trim()
  } catch {
    // Ignore storage access issues
  }
  return API_CONFIG.baseURL
}

export function syncApiClientConfig() {
  apiClient.defaults.baseURL = getActiveBaseURL()
}

export function delay(ms = 320) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}
