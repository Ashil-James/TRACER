import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { INITIAL_INVESTIGATIONS, MOCK_CAMERAS, MOCK_EVIDENCE, MOCK_VIDEOS } from '@/data/mockData'
import {
  deleteInvestigation as deleteInvestigationApi,
  renameInvestigation as renameInvestigationApi,
  sendInvestigationQuery,
} from '@/services/investigationsService'
import { deleteVideo as deleteVideoApi, uploadVideo as uploadVideoApi } from '@/services/videosService'
import { API_CONFIG } from '@/services/endpoints'

const STORAGE_KEY_INVESTIGATIONS = 'tracer_investigations_v1'
const STORAGE_KEY_SETTINGS = 'tracer_settings_v1'

const TracerContext = createContext(null)

function readSavedInvestigations() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY_INVESTIGATIONS)
    if (!raw) return INITIAL_INVESTIGATIONS
    const parsed = JSON.parse(raw)
    if (Array.isArray(parsed) && parsed.length > 0) return parsed
  } catch {
    // Fallback to seed demo conversations
  }
  return INITIAL_INVESTIGATIONS
}

function readSavedSettings() {
  const defaults = {
    apiBaseUrl: API_CONFIG.baseURL,
    useMockData: API_CONFIG.useMockData,
    showConfidenceScores: true,
    showDemoBadge: true,
    defaultCameraScope: 'all',
    investigatorName: 'Investigator',
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY_SETTINGS)
    if (!raw) return defaults
    return { ...defaults, ...JSON.parse(raw) }
  } catch {
    return defaults
  }
}

function deriveInvestigationTitle(query) {
  const cleaned = query.trim().replace(/\s+/g, ' ')
  if (cleaned.length <= 42) return cleaned
  return `${cleaned.slice(0, 40).trim()}…`
}

export function TracerProvider({ children }) {
  const [videos, setVideos] = useState(MOCK_VIDEOS)
  const [evidence, setEvidence] = useState(MOCK_EVIDENCE)
  const [investigations, setInvestigations] = useState(readSavedInvestigations)
  const [activeInvestigationId, setActiveInvestigationId] = useState(null)
  const [settings, setSettings] = useState(readSavedSettings)
  const [isQuerying, setIsQuerying] = useState(false)
  const [queryError, setQueryError] = useState(null)
  const [searchOpen, setSearchOpen] = useState(false)

  // Track object URLs so we can revoke them when local uploads are deleted
  const localObjectUrlsRef = useRef(new Set())

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY_INVESTIGATIONS, JSON.stringify(investigations))
    } catch {
      // Ignore quota errors
    }
  }, [investigations])

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY_SETTINGS, JSON.stringify(settings))
      window.localStorage.setItem('tracer_use_mock_data', String(settings.useMockData))
      window.localStorage.setItem('tracer_api_base_url', settings.apiBaseUrl || '')
    } catch {
      // Ignore storage errors
    }
  }, [settings])

  useEffect(() => {
    const urls = localObjectUrlsRef.current
    return () => {
      urls.forEach((url) => URL.revokeObjectURL(url))
      urls.clear()
    }
  }, [])

  // Keyboard shortcut Cmd/Ctrl + K for quick search
  useEffect(() => {
    const handler = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearchOpen((prev) => !prev)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  const cameras = useMemo(() => {
    const map = new Map()
    MOCK_CAMERAS.forEach((cam) => map.set(cam.camera_id, cam))
    videos.forEach((v) => {
      if (!map.has(v.camera_id)) {
        map.set(v.camera_id, {
          camera_id: v.camera_id,
          name: v.camera_name || v.camera_id,
          location: v.location || 'Uploaded archive',
        })
      }
    })
    return Array.from(map.values())
  }, [videos])

  const activeInvestigation = useMemo(
    () => investigations.find((item) => item.id === activeInvestigationId) || null,
    [investigations, activeInvestigationId]
  )

  const startNewInvestigation = useCallback(() => {
    setActiveInvestigationId(null)
    setQueryError(null)
  }, [])

  const selectInvestigation = useCallback((id) => {
    setActiveInvestigationId(id)
    setQueryError(null)
  }, [])

  const sendMessage = useCallback(
    async (queryText, options = {}) => {
      const trimmed = (queryText || '').trim()
      if (!trimmed || isQuerying) return null

      setQueryError(null)
      const nowIso = new Date().toISOString()
      const cameraScope = options.cameraScope || settings.defaultCameraScope || 'all'
      const crossCameraMode = Boolean(options.crossCameraMode)
      const eventType = options.eventType || 'all'

      let targetId = options.investigationId ?? activeInvestigationId
      const userMessage = {
        id: `msg_u_${Date.now()}`,
        role: 'user',
        content: trimmed,
        created_at: nowIso,
      }

      if (!targetId) {
        targetId = `inv_${Date.now()}`
        const newInv = {
          id: targetId,
          title: deriveInvestigationTitle(trimmed),
          created_at: nowIso,
          updated_at: nowIso,
          camera_scope: cameraScope,
          messages: [userMessage],
        }
        setInvestigations((prev) => [newInv, ...prev])
        setActiveInvestigationId(targetId)
      } else {
        setInvestigations((prev) =>
          prev.map((inv) =>
            inv.id === targetId
              ? {
                  ...inv,
                  updated_at: nowIso,
                  camera_scope: cameraScope,
                  messages: [...inv.messages, userMessage],
                }
              : inv
          )
        )
      }

      setIsQuerying(true)
      try {
        const res = await sendInvestigationQuery({
          query: trimmed,
          investigationId: targetId,
          cameraScope,
          crossCameraMode,
          eventType,
          evidencePool: evidence,
        })
        const assistantMessage = {
          id: `msg_a_${Date.now()}`,
          role: 'assistant',
          content: res.data.answer,
          evidence_ids: res.data.evidence_ids || [],
          status: res.data.status || 'matched',
          created_at: new Date().toISOString(),
        }
        setInvestigations((prev) =>
          prev.map((inv) =>
            inv.id === targetId
              ? {
                  ...inv,
                  updated_at: assistantMessage.created_at,
                  messages: [...inv.messages, assistantMessage],
                }
              : inv
          )
        )
        return targetId
      } catch (err) {
        const message = err.message || 'Failed to retrieve investigation evidence.'
        setQueryError(message)
        const errorMessage = {
          id: `msg_e_${Date.now()}`,
          role: 'assistant',
          content: message,
          evidence_ids: [],
          status: 'error',
          created_at: new Date().toISOString(),
        }
        setInvestigations((prev) =>
          prev.map((inv) =>
            inv.id === targetId
              ? {
                  ...inv,
                  updated_at: errorMessage.created_at,
                  messages: [...inv.messages, errorMessage],
                }
              : inv
          )
        )
        return targetId
      } finally {
        setIsQuerying(false)
      }
    },
    [activeInvestigationId, evidence, isQuerying, settings.defaultCameraScope]
  )

  const renameInvestigationById = useCallback(async (id, newTitle) => {
    const clean = newTitle.trim()
    if (!clean) return
    await renameInvestigationApi(id, clean)
    setInvestigations((prev) =>
      prev.map((inv) => (inv.id === id ? { ...inv, title: clean } : inv))
    )
  }, [])

  const deleteInvestigationById = useCallback(
    async (id) => {
      await deleteInvestigationApi(id)
      setInvestigations((prev) => prev.filter((inv) => inv.id !== id))
      setActiveInvestigationId((curr) => (curr === id ? null : curr))
    },
    []
  )

  const uploadNewVideo = useCallback(async (file, metadata, onProgress) => {
    const res = await uploadVideoApi(file, metadata, onProgress)
    const record = res.data
    if (record.clip_url && record.clip_url.startsWith('blob:')) {
      localObjectUrlsRef.current.add(record.clip_url)
    }
    setVideos((prev) => [record, ...prev])
    return record
  }, [])

  const advanceVideoStatus = useCallback((videoId, status, extra = {}) => {
    setVideos((prev) =>
      prev.map((v) =>
        v.video_id === videoId
          ? {
              ...v,
              status,
              progress: status === 'Completed' ? 100 : status === 'Processing' ? extra.progress ?? 52 : status === 'Failed' ? 0 : 100,
              ...extra,
            }
          : v
      )
    )
  }, [])

  const deleteVideoById = useCallback(async (videoId) => {
    await deleteVideoApi(videoId)
    setVideos((prev) => {
      const target = prev.find((v) => v.video_id === videoId)
      if (target?.clip_url && localObjectUrlsRef.current.has(target.clip_url)) {
        URL.revokeObjectURL(target.clip_url)
        localObjectUrlsRef.current.delete(target.clip_url)
      }
      return prev.filter((v) => v.video_id !== videoId)
    })
    setEvidence((prev) => prev.filter((e) => e.video_id !== videoId))
  }, [])

  const updateSettings = useCallback((patch) => {
    setSettings((prev) => ({ ...prev, ...patch }))
  }, [])

  const resetDemoData = useCallback(() => {
    setVideos(MOCK_VIDEOS)
    setEvidence(MOCK_EVIDENCE)
    setInvestigations(INITIAL_INVESTIGATIONS)
    setActiveInvestigationId(null)
    setQueryError(null)
  }, [])

  const value = useMemo(
    () => ({
      videos,
      evidence,
      cameras,
      investigations,
      activeInvestigation,
      activeInvestigationId,
      settings,
      isQuerying,
      queryError,
      searchOpen,
      setSearchOpen,
      startNewInvestigation,
      selectInvestigation,
      sendMessage,
      renameInvestigationById,
      deleteInvestigationById,
      uploadNewVideo,
      advanceVideoStatus,
      deleteVideoById,
      updateSettings,
      resetDemoData,
    }),
    [
      videos,
      evidence,
      cameras,
      investigations,
      activeInvestigation,
      activeInvestigationId,
      settings,
      isQuerying,
      queryError,
      searchOpen,
      startNewInvestigation,
      selectInvestigation,
      sendMessage,
      renameInvestigationById,
      deleteInvestigationById,
      uploadNewVideo,
      advanceVideoStatus,
      deleteVideoById,
      updateSettings,
      resetDemoData,
    ]
  )

  return <TracerContext.Provider value={value}>{children}</TracerContext.Provider>
}

export function useTracer() {
  const ctx = useContext(TracerContext)
  if (!ctx) throw new Error('useTracer must be used inside TracerProvider')
  return ctx
}
