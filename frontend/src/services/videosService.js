import { apiClient, delay, isMockMode, resolveMediaUrl, syncApiClientConfig } from './apiClient'
import { ENDPOINTS } from './endpoints'
import { MOCK_CAMERAS, MOCK_VIDEOS } from '@/data/mockData'

const STATUS_DISPLAY_MAP = {
  uploaded: 'Uploaded',
  queued: 'Queued',
  processing: 'Processing',
  completed: 'Completed',
  failed: 'Failed',
}

export function normalizeVideoStatus(status) {
  if (!status) return 'Uploaded'
  const key = String(status).trim().toLowerCase()
  return STATUS_DISPLAY_MAP[key] || status
}

export function normalizeVideoRecord(raw) {
  if (!raw) return null
  const videoUrl = resolveMediaUrl(raw.video_url || raw.clip_url)
  return {
    ...raw,
    video_id: String(raw.video_id),
    status: normalizeVideoStatus(raw.status),
    raw_status: String(raw.status || 'uploaded').toLowerCase(),
    progress: typeof raw.progress === 'number' ? Math.round(raw.progress) : 0,
    thumbnail_url: resolveMediaUrl(raw.thumbnail_url),
    video_url: videoUrl,
    clip_url: videoUrl,
    is_mock: Boolean(raw.is_mock),
  }
}

export async function listCameras() {
  if (isMockMode()) {
    await delay(120)
    return { data: MOCK_CAMERAS, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.cameras, { params: { active_only: true } })
  return { data: response.data || [], source: 'api' }
}

export async function listVideos() {
  if (isMockMode()) {
    await delay(220)
    return { data: MOCK_VIDEOS, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.videos)
  const items = Array.isArray(response.data) ? response.data.map(normalizeVideoRecord) : []
  return { data: items, source: 'api' }
}

export async function getVideoById(videoId) {
  if (isMockMode()) {
    await delay(180)
    const found = MOCK_VIDEOS.find((v) => v.video_id === videoId)
    return { data: found || null, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.videoById(videoId))
  return { data: normalizeVideoRecord(response.data), source: 'api' }
}

export async function getVideoTracks(videoId, signal) {
  if (isMockMode()) return []
  syncApiClientConfig()
  const { data } = await apiClient.get(ENDPOINTS.videoTracks(videoId), { signal })
  return data
}

export async function reprocessVideo(videoId) {
  syncApiClientConfig()
  return apiClient.post(ENDPOINTS.reprocessVideo(videoId))
}

export async function getVideoStatus(videoId) {
  if (isMockMode()) {
    return { data: null, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.videoStatus(videoId))
  const d = response.data
  return {
    data: d
      ? {
          ...d,
          status: normalizeVideoStatus(d.status),
          raw_status: String(d.status || '').toLowerCase(),
          progress: typeof d.progress === 'number' ? Math.round(d.progress) : 0,
        }
      : null,
    source: 'api',
  }
}

/**
 * Uploads a pre-recorded video file with metadata.
 * Calls onProgress(percent) during upload.
 */
export async function uploadVideo(file, metadata, onProgress) {
  if (isMockMode()) {
    const steps = [18, 42, 68, 88, 100]
    for (const pct of steps) {
      await delay(260)
      onProgress?.(pct)
    }
    const ext = file.name.split('.').pop()?.toUpperCase() || 'MP4'
    const record = {
      video_id: `vid_local_${Date.now()}`,
      title: metadata.title || file.name.replace(/\.[^.]+$/, ''),
      filename: file.name,
      camera_id: metadata.cameraId || 'cam_custom',
      camera_name: metadata.cameraName || metadata.cameraId || 'Uploaded Camera',
      location: metadata.location || 'Unspecified location',
      recorded_at: metadata.recordedAt || new Date().toISOString(),
      uploaded_at: new Date().toISOString(),
      duration_sec: metadata.durationSec ?? null,
      file_size_bytes: file.size,
      format: ext,
      resolution: metadata.resolution || '—',
      status: 'Uploaded',
      progress: 100,
      thumbnail_url: metadata.thumbnailUrl || null,
      clip_url: URL.createObjectURL(file),
      is_local_upload: true,
      is_mock: true,
      notes: metadata.notes || 'Uploaded locally in browser demo mode (not persisted to backend yet).',
    }
    return { data: record, source: 'mock' }
  }

  syncApiClientConfig()
  const formData = new FormData()
  formData.append('file', file)
  formData.append('camera_id', metadata.cameraId || '')
  if (metadata.title) formData.append('title', metadata.title)
  if (metadata.recordedAt) formData.append('recorded_at', metadata.recordedAt)

  const response = await apiClient.post(ENDPOINTS.videoUpload, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 0, // Allow large MP4 uploads without premature axios timeout
    onUploadProgress: (progressEvent) => {
      if (!progressEvent.total) return
      const pct = Math.round((progressEvent.loaded * 100) / progressEvent.total)
      onProgress?.(pct)
    },
  })
  return { data: normalizeVideoRecord(response.data), source: 'api' }
}

export async function deleteVideo(videoId) {
  if (isMockMode()) {
    await delay(180)
    return { data: { deleted: true, video_id: videoId }, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.delete(ENDPOINTS.videoById(videoId))
  return { data: response.data, source: 'api' }
}
