/**
 * Centralized API configuration for T.R.A.C.E.R. FastAPI backend integration.
 *
 * IMPORTANT: Backend routes and response schemas are NOT finalized yet.
 * All paths below are placeholder proposals designed to match the database
 * schema in /db/schema.sql so they can be updated in one single place once
 * the FastAPI contract is locked in.
 */

export const API_CONFIG = {
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1',
  timeoutMs: 30000,
  /**
   * When true, service modules return clearly separated mock data from
   * src/data/mockData.js instead of sending network requests.
   * Set VITE_USE_MOCK_DATA=false in frontend/.env once FastAPI is running.
   */
  useMockData: import.meta.env.VITE_USE_MOCK_DATA !== 'false',
}

export const ENDPOINTS = {
  // System
  health: '/health',

  // Uploaded Pre-recorded Videos (not finalized)
  videos: '/videos',
  videoById: (videoId) => `/videos/${encodeURIComponent(videoId)}`,
  videoUpload: '/videos/upload',
  videoStatus: (videoId) => `/videos/${encodeURIComponent(videoId)}/status`,

  // Investigation Chat & Retrieval (not finalized)
  investigations: '/investigations',
  investigationById: (id) => `/investigations/${encodeURIComponent(id)}`,
  investigationMessages: (id) => `/investigations/${encodeURIComponent(id)}/messages`,
  query: '/investigations/query',

  // Retrieved Evidence Events (not finalized)
  evidence: '/evidence',
  evidenceById: (eventId) => `/evidence/${encodeURIComponent(eventId)}`,
}
