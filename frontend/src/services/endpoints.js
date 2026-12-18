/**
 * Centralized API configuration for T.R.A.C.E.R. FastAPI backend integration.
 */

export const API_CONFIG = {
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api',
  timeoutMs: 30000,
  /**
   * When true, service modules return clearly separated mock data from
   * src/data/mockData.js instead of sending network requests.
   * Set VITE_USE_MOCK_DATA=false in frontend/.env to connect to FastAPI.
   */
  useMockData: import.meta.env.VITE_USE_MOCK_DATA !== 'false',
}

export const ENDPOINTS = {
  // System
  health: '/health',

  // Cameras
  cameras: '/cameras',
  cameraById: (cameraId) => `/cameras/${encodeURIComponent(cameraId)}`,

  // Uploaded Pre-recorded Videos & Processing Jobs
  videos: '/videos',
  videoById: (videoId) => `/videos/${encodeURIComponent(videoId)}`,
  videoUpload: '/videos/upload',
  videoStatus: (videoId) => `/videos/${encodeURIComponent(videoId)}/status`,
  videoTracks: (videoId) => `/videos/${encodeURIComponent(videoId)}/tracks`,
  reprocessVideo: (videoId) => `/videos/${encodeURIComponent(videoId)}/reprocess`,

  // Events & Evidence
  events: '/events',
  eventById: (eventId) => `/events/${encodeURIComponent(eventId)}`,
  evidence: '/evidence',
  evidenceById: (eventId) => `/evidence/${encodeURIComponent(eventId)}`,

  // Investigation Chat & Retrieval (future stages)
  investigations: '/investigations',
  investigationById: (id) => `/investigations/${encodeURIComponent(id)}`,
  investigationMessages: (id) => `/investigations/${encodeURIComponent(id)}/messages`,
  query: '/investigations/query',
}
