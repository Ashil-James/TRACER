import { apiClient, delay, isMockMode, syncApiClientConfig } from './apiClient'
import { ENDPOINTS } from './endpoints'
import { MOCK_VIDEOS } from '@/data/mockData'

/**
 * Video management & upload service.
 * Ready for FastAPI integration via Axios once backend endpoints are finalized.
 */

export async function listVideos() {
  if (isMockMode()) {
    await delay(220)
    return { data: MOCK_VIDEOS, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.videos)
  return { data: response.data, source: 'api' }
}

export async function getVideoById(videoId) {
  if (isMockMode()) {
    await delay(180)
    const found = MOCK_VIDEOS.find((v) => v.video_id === videoId)
    return { data: found || null, source: 'mock' }
  }
  syncApiClientConfig()
  const response = await apiClient.get(ENDPOINTS.videoById(videoId))
  return { data: response.data, source: 'api' }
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
  formData.append('title', metadata.title || '')
  formData.append('camera_id', metadata.cameraId || '')
  formData.append('camera_name', metadata.cameraName || '')
  formData.append('location', metadata.location || '')
  if (metadata.recordedAt) formData.append('recorded_at', metadata.recordedAt)

  const response = await apiClient.post(ENDPOINTS.videoUpload, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (progressEvent) => {
      if (!progressEvent.total) return
      const pct = Math.round((progressEvent.loaded * 100) / progressEvent.total)
      onProgress?.(pct)
    },
  })
  return { data: response.data, source: 'api' }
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
