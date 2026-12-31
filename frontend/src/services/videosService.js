import { apiClient, resolveMediaUrl } from './apiClient'
import { ENDPOINTS } from './endpoints'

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
  const response = await apiClient.get(ENDPOINTS.cameras, { params: { active_only: true } })
  return { data: response.data || [], source: 'api' }
}

export async function listVideos() {
  const response = await apiClient.get(ENDPOINTS.videos)
  const items = Array.isArray(response.data) ? response.data.map(normalizeVideoRecord) : []
  return { data: items, source: 'api' }
}

export async function getVideoById(videoId) {
  const response = await apiClient.get(ENDPOINTS.videoById(videoId))
  return { data: normalizeVideoRecord(response.data), source: 'api' }
}

export async function getVideoTracks(videoId, signal) {
  const { data } = await apiClient.get(ENDPOINTS.videoTracks(videoId), { signal })
  return data.map((t) => ({
    ...t,
    best_crop_url: resolveMediaUrl(t.best_crop_url),
    keyframes: (t.keyframes || []).map((v) => ({ ...v, crop_url: resolveMediaUrl(v.crop_url) })),
  }))
}

export async function reprocessVideo(videoId) {
  return apiClient.post(ENDPOINTS.reprocessVideo(videoId))
}

export async function getVideoStatus(videoId) {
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
  const response = await apiClient.delete(ENDPOINTS.videoById(videoId))
  return { data: response.data, source: 'api' }
}
