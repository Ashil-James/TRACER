import React, { createContext, useContext, useState, useRef, useEffect, useCallback } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  getVideoTracks,
  listVideos,
  listCameras,
  uploadVideo,
  deleteVideo,
} from '@/services/videosService'
import { listEvidence } from '@/services/evidenceService'
import { answerFor, matchEvents, canSearchTracks, trackMatches } from '@/lib/search'
import { toast } from 'sonner'

const Context = createContext(null)
export const useTracer = () => useContext(Context)
export const pending = (v) => ['Uploaded', 'Queued', 'Processing'].includes(v.status)
const key = 'tracer_investigations_v1'
function saved() {
  try {
    return JSON.parse(localStorage.getItem(key) || '[]').filter(
      (i) =>
        !/^inv_0[1-4]$/.test(i.id) &&
        !i.messages.some(
          (m) =>
            m.role === 'assistant' &&
            (m.evidence_ids?.some((id) => String(id).startsWith('evt_')) ||
              /demo event|demo videos|mock dataset/i.test(m.content)),
        ),
    )
  } catch {
    return []
  }
}
export function TracerProvider({ children }) {
  const [videos, setVideos] = useState([])
  const [cameras, setCameras] = useState([])
  const [investigations, setHistory] = useState(saved)
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const active = investigations.find((i) => i.id === params.get('chat'))?.id || null
  const [searching, setSearching] = useState(null)
  const [loading, setLoading] = useState(true)
  const [offline, setOffline] = useState(false)
  const [upload, setUpload] = useState(null)
  const generation = useRef(0)
  const [retrying, setRetrying] = useState(false)
  const previous = useRef([])
  useEffect(() => {
    for (const v of videos) {
      if (!previous.current.some((old) => old.video_id === v.video_id && pending(old))) continue
      if (v.status === 'Completed' && params.get('video') !== v.video_id)
        toast.success(v.title + ' is ready.', {
          action: { label: 'Ask a question', onClick: () => navigate('/?video=' + v.video_id) },
        })
      if (v.status === 'Failed')
        toast.error('Could not process ' + v.title + '. Open Videos to try again.')
    }
    previous.current = videos
  }, [videos, params, navigate])
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(investigations))
    } catch {
      toast.error('Could not save history on this device.')
    }
  }, [investigations])
  const refresh = useCallback(async (manual = false) => {
    const id = ++generation.current
    if (manual) setRetrying(true)
    try {
      const [v, c] = await Promise.all([listVideos(), listCameras()])
      if (id !== generation.current) return
      setVideos(v.data.filter((item) => !item.is_mock))
      setCameras(c.data)
      setOffline(false)
    } catch {
      if (id === generation.current) setOffline(true)
    } finally {
      if (id === generation.current) {
        setLoading(false)
        setRetrying(false)
      }
    }
  }, [])
  useEffect(() => {
    refresh()
  }, [refresh])
  const processing = videos.some(pending)
  useEffect(() => {
    if (loading || retrying || (!processing && !offline)) return
    let cancelled = false
    let timer
    async function poll() {
      await refresh()
      if (!cancelled) timer = setTimeout(poll, offline ? 10000 : 2500)
    }
    timer = setTimeout(poll, offline ? 10000 : 2500)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [loading, retrying, offline, processing, videos, refresh])
  async function addVideo(file, metadata) {
    setUpload({ name: file.name, progress: 0 })
    try {
      const { data } = await uploadVideo(file, metadata, (progress) =>
        setUpload({ name: file.name, progress }),
      )
      generation.current++
      setRetrying(false)
      setVideos((prev) => [data, ...prev.filter((v) => v.video_id !== data.video_id)])
      toast.success('Upload complete')
      return data
    } catch (error) {
      toast.error(
        error.status === 413
          ? 'This video is too large.'
          : 'Upload failed. Check the MP4 file and your connection, then try again.',
      )
    } finally {
      setUpload(null)
    }
  }
  async function removeVideo(id) {
    await deleteVideo(id)
    generation.current++
    setRetrying(false)
    setVideos((prev) => prev.filter((v) => v.video_id !== id))
  }
  async function ask(query, camera, videoId, { inPlayer = false } = {}) {
    const video = videos.find((v) => v.video_id === videoId)
    if (searching || (videoId && video?.status !== 'Completed')) return
    const continuing =
      active &&
      (!inPlayer || investigations.some((chat) => chat.id === active && chat.video_id === videoId))
    const id = continuing ? active : 'inv_' + Date.now()
    const now = new Date().toISOString()
    const current = investigations.find((i) => i.id === id) || {
      id,
      title: query.slice(0, 70),
      messages: [],
      created_at: now,
    }
    setHistory((prev) => [
      {
        ...current,
        camera_scope: camera,
        video_id: videoId,
        video_title: video?.title,
        updated_at: now,
        messages: [...current.messages, { role: 'user', content: query }],
      },
      ...prev.filter((i) => i.id !== id),
    ])
    if (!continuing) {
      if (inPlayer) {
        const next = new URLSearchParams(params)
        next.set('chat', id)
        navigate({ search: next.toString() }, { replace: true })
      } else navigate('/?chat=' + id, { replace: true })
    }
    setSearching(id)
    let answer
    try {
      if (canSearchTracks(query, video)) {
        try {
          const tracks = await getVideoTracks(videoId)
          const matched = trackMatches(query, video, tracks)
          if (matched.length) answer = answerFor(matched, true)
        } catch (err) {
          if (err.status !== 409 && err.status !== 404) throw err
        }
      }
      if (!answer) {
        const hits = []
        let offset = 0
        while (true) {
          const { data } = await listEvidence({ videoId, cameraId: camera, offset })
          hits.push(...matchEvents(query, data, videos, camera, videoId))
          if (data.length < 500) break
          offset += data.length
        }
        answer = answerFor(hits)
      }
    } catch {
      answer = { content: 'Search failed. Check your connection and try again.' }
    }
    setHistory((prev) =>
      prev.map((i) =>
        i.id === id ? { ...i, messages: [...i.messages, { role: 'assistant', ...answer }] } : i,
      ),
    )
    setSearching(null)
  }
  return (
    <Context.Provider
      value={{
        videos,
        cameras,
        loading,
        retrying,
        offline,
        refresh,
        upload,
        addVideo,
        removeVideo,
        investigations,
        setHistory,
        active,
        searching,
        ask,
      }}
    >
      {children}
    </Context.Provider>
  )
}
