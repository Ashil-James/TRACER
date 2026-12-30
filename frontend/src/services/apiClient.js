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
  (error) => Promise.reject(error),
)

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const normalized = new Error(
      error.response?.data?.detail ||
        error.response?.data?.message ||
        (error.code === 'ECONNABORTED'
          ? 'Request timed out while contacting the T.R.A.C.E.R. backend.'
          : error.message || 'Unable to reach the T.R.A.C.E.R. backend.'),
    )
    normalized.status = error.response?.status ?? null
    normalized.originalError = error
    return Promise.reject(normalized)
  },
)

export function getBackendOrigin() {
  const base = API_CONFIG.baseURL.replace(/\/+$/, '')
  return base.replace(/\/api(?:\/v\d+)?$/, '')
}

export function resolveMediaUrl(rawUrl) {
  if (!rawUrl) return null
  if (/^(https?:|blob:|data:)/i.test(rawUrl)) return rawUrl
  const origin = getBackendOrigin()
  if (rawUrl.startsWith('/')) return `${origin}${rawUrl}`
  return `${origin}/${rawUrl}`
}
