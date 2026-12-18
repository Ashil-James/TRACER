import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  ArrowLeft,
  Calendar,
  Camera,
  Clock3,
  FileVideo,
  Film,
  MapPin,
  MessageSquareText,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
  Tag,
  Target,
  Volume2,
  VolumeX,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { EventTypeBadge, VideoStatusBadge } from '@/components/shared/StatusBadge'
import { EmptyState } from '@/components/shared/EmptyState'
import { TrackOverlay } from '@/components/shared/TrackOverlay'
import { trackSummary } from '@/lib/tracks'
import { useTracer } from '@/context/TracerContext'
import {
  cn,
  formatConfidence,
  formatDateTime,
  formatDuration,
  formatFileSize,
  formatTimestampLabel,
  getEventDisplaySummary,
} from '@/lib/utils'
import { getVideoById, reprocessVideo } from '@/services/videosService'
import { toast } from 'sonner'
import { getEvidenceById } from '@/services/evidenceService'

const SPEED_OPTIONS = [0.5, 1, 1.5, 2]

export function VideoPlayerPage() {
  const { eventId, videoId } = useParams()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const { videos, evidence, settings, startNewInvestigation, refreshBackendData, isSyncing } = useTracer()

  const videoRef = useRef(null)
  const autoplayRequested = searchParams.get('autoplay') === '1'
  const rawTime = searchParams.get('t')
  const requestedTime = rawTime !== null && rawTime !== '' ? Number(rawTime) : NaN

  const [fetchedEvent, setFetchedEvent] = useState(null)
  const [fetchedVideo, setFetchedVideo] = useState(null)

  const activeEvent = useMemo(
    () =>
      eventId
        ? evidence.find((e) => String(e.event_id) === String(eventId)) || fetchedEvent || null
        : null,
    [eventId, evidence, fetchedEvent]
  )

  const activeVideo = useMemo(() => {
    const id = videoId || activeEvent?.video_id
    if (!id) return null
    return videos.find((v) => String(v.video_id) === String(id)) ||
      (String(fetchedVideo?.video_id) === String(id) ? fetchedVideo : null)
  }, [videoId, activeEvent, videos, fetchedVideo])

  useEffect(() => {
    if (settings.useMockData) return undefined
    let cancelled = false
    if (eventId && !evidence.some((e) => String(e.event_id) === String(eventId))) {
      getEvidenceById(eventId)
        .then((res) => {
          if (!cancelled && res.data) setFetchedEvent(res.data)
        })
        .catch(() => {})
    }
    const targetVidId = videoId || activeEvent?.video_id
    if (targetVidId && !videos.some((v) => String(v.video_id) === String(targetVidId))) {
      getVideoById(targetVidId)
        .then((res) => {
          if (!cancelled && res.data) setFetchedVideo(res.data)
        })
        .catch(() => {})
    }
    return () => {
      cancelled = true
    }
  }, [eventId, videoId, activeEvent?.video_id, evidence, videos, settings.useMockData])

  const relatedEvents = useMemo(() => {
    if (!activeVideo) return []
    return evidence
      .filter((e) => String(e.video_id) === String(activeVideo.video_id))
      .sort((a, b) => (a.timestamp_sec ?? 0) - (b.timestamp_sec ?? 0))
  }, [activeVideo, evidence])

  const playingExtractedClip = Boolean(activeEvent?.clip_url)
  const mediaSrc = activeEvent?.clip_url || activeVideo?.clip_url || activeVideo?.video_url || null
  const hasRealMedia = Boolean(mediaSrc)
  const previewThumb = activeEvent?.thumbnail_url || activeVideo?.thumbnail_url || null

  const defaultDuration = playingExtractedClip
    ? 10
    : activeVideo?.duration_sec || activeEvent?.duration_sec || 600
  const initialTime = playingExtractedClip
    ? 0
    : Number.isFinite(requestedTime) && requestedTime >= 0
      ? requestedTime
      : activeEvent?.timestamp_sec ?? 0

  const [isPlaying, setIsPlaying] = useState(autoplayRequested)
  const [currentTime, setCurrentTime] = useState(initialTime)
  const [duration, setDuration] = useState(defaultDuration)
  const [muted, setMuted] = useState(false)
  const [playbackRate, setPlaybackRate] = useState(1)
  const [showTracks, setShowTracks] = useState(true)
  const [queueing, setQueueing] = useState(false)
  const counts = activeVideo?.track_counts
  const hasTracks = hasRealMedia && !playingExtractedClip && counts && Object.keys(counts).length > 0

  async function reprocess() {
    setQueueing(true)
    try {
      await reprocessVideo(activeVideo.video_id)
      await refreshBackendData()
      toast.success('Recording queued for tracking')
    } catch (error) {
      toast.error(error.message)
    } finally {
      setQueueing(false)
    }
  }

  // Reset player position when navigating between events/videos
  useEffect(() => {
    const nextDuration = playingExtractedClip
      ? 10
      : activeVideo?.duration_sec || activeEvent?.duration_sec || 600
    const nextStart = playingExtractedClip
      ? 0
      : Number.isFinite(requestedTime) && requestedTime >= 0
        ? requestedTime
        : activeEvent?.timestamp_sec ?? 0

    setDuration(nextDuration)
    setCurrentTime(Math.min(nextStart, nextDuration))
    setIsPlaying(autoplayRequested)

    if (videoRef.current) {
      videoRef.current.currentTime = nextStart
      videoRef.current.playbackRate = playbackRate
      if (autoplayRequested) {
        videoRef.current.play().catch(() => setIsPlaying(false))
      }
    }
  }, [eventId, videoId, mediaSrc, activeEvent?.timestamp_sec, activeVideo?.duration_sec, autoplayRequested, requestedTime, playingExtractedClip])

  // Smooth simulated timeline progression for mock previews (when no MP4 blob/URL exists)
  useEffect(() => {
    if (hasRealMedia || !isPlaying) return undefined
    const interval = setInterval(() => {
      setCurrentTime((prev) => {
        const next = prev + 0.25 * playbackRate
        if (next >= duration) {
          setIsPlaying(false)
          return duration
        }
        return next
      })
    }, 250)
    return () => clearInterval(interval)
  }, [hasRealMedia, isPlaying, playbackRate, duration])

  const seekTo = (sec) => {
    const clamped = Math.max(0, Math.min(sec, duration || 0))
    setCurrentTime(clamped)
    if (videoRef.current) {
      videoRef.current.currentTime = clamped
    }
  }

  const togglePlay = () => {
    if (hasRealMedia && videoRef.current) {
      if (videoRef.current.paused) {
        videoRef.current.play().then(() => setIsPlaying(true)).catch(() => setIsPlaying(false))
      } else {
        videoRef.current.pause()
        setIsPlaying(false)
      }
    } else {
      if (currentTime >= duration) setCurrentTime(0)
      setIsPlaying((prev) => !prev)
    }
  }

  const cycleSpeed = () => {
    const idx = SPEED_OPTIONS.indexOf(playbackRate)
    const next = SPEED_OPTIONS[(idx + 1) % SPEED_OPTIONS.length]
    setPlaybackRate(next)
    if (videoRef.current) videoRef.current.playbackRate = next
  }

  const toggleMute = () => {
    setMuted((prev) => {
      const next = !prev
      if (videoRef.current) videoRef.current.muted = next
      return next
    })
  }

  if (!activeEvent && !activeVideo) {
    if (isSyncing) return <p className="p-6 text-sm text-muted-foreground">Loading recording…</p>
    return (
      <div className="flex h-full items-center justify-center p-8">
        <EmptyState
          icon={Film}
          title="Recording or evidence not found"
          description="This clip may have been removed from the session library or the link is no longer valid."
          action={
            <Button variant="outline" onClick={() => navigate('/videos')}>
              Back to Video Library
            </Button>
          }
        />
      </div>
    )
  }

  const confidenceLabel =
    activeEvent && settings.showConfidenceScores && typeof activeEvent.confidence === 'number'
      ? formatConfidence(activeEvent.confidence)
      : null

  const progressPct = duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto bg-white thin-scroll">
      <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-8 sm:py-7">
        {/* Top Back Navigation */}
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <Button
              variant="outline"
              size="icon-sm"
              onClick={() => navigate(-1)}
              aria-label="Go back"
              className="rounded-xl"
            >
              <ArrowLeft className="h-4 w-4" />
            </Button>
            <div className="min-w-0">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-lavender-600">
                {activeEvent ? 'Evidence Playback & Details' : 'Recorded Video Player'}
              </p>
              <h1 className="truncate text-xl font-semibold tracking-[-0.02em] text-[#161624]">
                {activeEvent?.camera_name || activeVideo?.title || activeVideo?.filename}
              </h1>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {activeEvent && activeEvent.video_id && playingExtractedClip && (
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  navigate(`/videos/${activeEvent.video_id}?t=${activeEvent.timestamp_sec}&autoplay=1`)
                }
                className="rounded-xl"
              >
                <Target className="h-3.5 w-3.5" />
                Full video @ {formatTimestampLabel(activeEvent.timestamp_sec)}
              </Button>
            )}
            {activeEvent && !playingExtractedClip && (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => seekTo(activeEvent.timestamp_sec)}
                className="rounded-xl"
              >
                <Target className="h-3.5 w-3.5" />
                Jump to {formatTimestampLabel(activeEvent.timestamp_sec)}
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                startNewInvestigation()
                navigate('/')
              }}
              className="rounded-xl"
            >
              <MessageSquareText className="h-3.5 w-3.5" />
              New Chat Search
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Player Column */}
          <div className="space-y-4 lg:col-span-8">
            <div className="overflow-hidden rounded-2xl border border-[#E6E5F0] bg-[#13131E] shadow-card">
              {/* Viewport */}
              <div className="relative aspect-video w-full overflow-hidden bg-[#13131E]">
                {hasRealMedia ? (
                  <video
                    ref={videoRef}
                    src={mediaSrc}
                    poster={previewThumb || undefined}
                    muted={muted}
                    playsInline
                    className="h-full w-full object-contain"
                    onLoadedMetadata={(e) => {
                      const d = e.currentTarget.duration
                      if (Number.isFinite(d) && d > 0) setDuration(d)
                    }}
                    onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                    onPlay={() => setIsPlaying(true)}
                    onPause={() => setIsPlaying(false)}
                    onEnded={() => setIsPlaying(false)}
                  />
                ) : previewThumb ? (
                  <>
                    <img
                      src={previewThumb}
                      alt={getEventDisplaySummary(activeEvent) || activeVideo?.filename || 'Recorded frame'}
                      className={cn(
                        'h-full w-full object-cover transition-transform duration-700',
                        isPlaying && 'scale-[1.03]'
                      )}
                    />
                    <div className="cctv-scanlines pointer-events-none absolute inset-0" />
                  </>
                ) : (
                  <div className="flex h-full w-full flex-col items-center justify-center gap-2 text-[#9B9BB3]">
                    <Film className="h-10 w-10 opacity-60" />
                    <p className="text-sm font-medium">No video stream available in demo mode</p>
                    <p className="text-xs text-[#7D7D96]">
                      Connect FastAPI backend or upload a local MP4 to enable native playback.
                    </p>
                  </div>
                )}

                {hasTracks && <TrackOverlay videoRef={videoRef} video={activeVideo} visible={showTracks} />}

                {/* Subtle top-left camera metadata overlay (no LIVE indicator) */}
                <div className="pointer-events-none absolute left-3.5 top-3.5 flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-lg bg-black/60 px-2.5 py-1 font-mono text-[11px] font-medium text-white backdrop-blur-sm">
                    <span className="h-1.5 w-1.5 rounded-full bg-lavender-300" />
                    {activeEvent?.camera_id || activeVideo?.camera_id}
                  </span>
                  {!hasRealMedia && (
                    <span className="rounded-lg bg-black/60 px-2 py-1 text-[10.5px] font-medium text-white/90 backdrop-blur-sm">
                      Preview frame · Mock timeline
                    </span>
                  )}
                </div>

                {/* Click-to-toggle overlay */}
                <button
                  type="button"
                  onClick={togglePlay}
                  aria-label={isPlaying ? 'Pause video' : 'Play video'}
                  className="group absolute inset-0 flex items-center justify-center focus:outline-none"
                >
                  <div
                    className={cn(
                      'flex h-14 w-14 items-center justify-center rounded-full bg-white/90 text-[#171723] shadow-lg backdrop-blur-sm transition-all',
                        hasTracks && showTracks && 'absolute bottom-3 right-3 h-10 w-10',
                      isPlaying
                        ? 'opacity-0 group-hover:opacity-100'
                        : 'opacity-100 hover:scale-105'
                    )}
                  >
                    {isPlaying ? (
                      <Pause className="h-6 w-6 fill-current" />
                    ) : (
                      <Play className="ml-0.5 h-6 w-6 fill-current" />
                    )}
                  </div>
                </button>
              </div>

              {/* Controls Bar */}
              <div className="space-y-2.5 bg-[#181826] px-4 py-3 text-white">
                {/* Timeline scrubber with event markers */}
                <div className="relative flex h-6 items-center">
                  <div className="relative h-1.5 w-full rounded-full bg-white/20">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-[#A590F0] to-[#7AA2F7]"
                      style={{ width: `${progressPct}%` }}
                    />
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(1, duration)}
                    step={0.5}
                    value={Math.min(currentTime, duration)}
                    onChange={(e) => seekTo(Number(e.target.value))}
                    aria-label="Seek timeline"
                    className="absolute inset-0 z-[5] h-full w-full cursor-pointer opacity-0"
                  />
                  {/* Clickable evidence timestamp pins on timeline (shown on full source recording) */}
                  {!playingExtractedClip &&
                    relatedEvents.map((evt) => {
                      const leftPct = duration > 0 ? (evt.timestamp_sec / duration) * 100 : 0
                      const isCurrent = String(activeEvent?.event_id) === String(evt.event_id)
                    return (
                      <button
                        key={evt.event_id}
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          seekTo(evt.timestamp_sec)
                        }}
                        aria-label={`Jump to ${formatTimestampLabel(evt.timestamp_sec)} ${evt.event_type}`}
                        title={`${formatTimestampLabel(evt.timestamp_sec)} — ${evt.event_type}`}
                        style={{ left: `${Math.min(99, Math.max(1, leftPct))}%` }}
                        className={cn(
                          'absolute top-1/2 z-10 -translate-x-1/2 -translate-y-1/2 rounded-full transition-transform hover:scale-125 focus:outline-none focus-visible:ring-2 focus-visible:ring-lavender-300',
                          isCurrent
                            ? 'h-3.5 w-3.5 bg-white ring-2 ring-lavender-400'
                            : 'h-2.5 w-2.5 bg-lavender-300 ring-1 ring-black/40'
                        )}
                      />
                    )
                  })}
                </div>

                {/* Transport buttons */}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={togglePlay}
                      className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10 text-white transition-colors hover:bg-white/20"
                      aria-label={isPlaying ? 'Pause' : 'Play'}
                    >
                      {isPlaying ? (
                        <Pause className="h-4 w-4" />
                      ) : (
                        <Play className="ml-0.5 h-4 w-4" />
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => seekTo(currentTime - 10)}
                      className="flex h-8 w-8 items-center justify-center rounded-lg text-white/80 transition-colors hover:bg-white/10 hover:text-white"
                      aria-label="Rewind 10 seconds"
                      title="Back 10s"
                    >
                      <RotateCcw className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => seekTo(currentTime + 10)}
                      className="flex h-8 w-8 items-center justify-center rounded-lg text-white/80 transition-colors hover:bg-white/10 hover:text-white"
                      aria-label="Forward 10 seconds"
                      title="Forward 10s"
                    >
                      <RotateCw className="h-4 w-4" />
                    </button>
                    <span className="ml-2 font-mono text-xs text-white/90">
                      {formatTimestampLabel(currentTime)}
                      <span className="text-white/45"> / {formatDuration(duration)}</span>
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    {hasTracks && (
                      <button
                        type="button"
                        aria-pressed={showTracks}
                        onClick={() => setShowTracks((prev) => !prev)}
                        className={cn(
                          'rounded-lg px-2.5 py-1.5 text-xs font-medium',
                          showTracks ? 'bg-lavender-200 text-[#181826]' : 'bg-white/10 hover:bg-white/20'
                        )}
                      >
                        Track boxes
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={cycleSpeed}
                      className="rounded-lg bg-white/10 px-2.5 py-1 font-mono text-[11px] font-medium text-white transition-colors hover:bg-white/20"
                      title="Playback speed"
                    >
                      {playbackRate}×
                    </button>
                    <button
                      type="button"
                      onClick={toggleMute}
                      className="flex h-8 w-8 items-center justify-center rounded-lg text-white/80 transition-colors hover:bg-white/10 hover:text-white"
                      aria-label={muted ? 'Unmute' : 'Mute'}
                    >
                      {muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
              </div>
            </div>

            {/* Event Description Card */}
            {activeEvent && (
              <Card className="border-[#EAE9F2] shadow-xs">
                <CardHeader className="pb-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="text-[15px]">Event Description</CardTitle>
                    <div className="flex items-center gap-2">
                      <EventTypeBadge eventType={activeEvent.event_type} />
                      {confidenceLabel && (
                        <Badge variant="secondary" className="font-mono text-[11px]">
                          {confidenceLabel} match
                        </Badge>
                      )}
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <p className="text-[14px] leading-relaxed text-[#26263A]">
                    {getEventDisplaySummary(activeEvent)}
                  </p>
                  {!activeEvent.vlm_caption && (
                    <p className="text-[11.5px] text-muted-foreground">
                      Zone: <span className="font-mono text-foreground">{activeEvent.zone_name}</span> · VLM
                      caption is NULL in Pipeline A (populated in a later stage).
                    </p>
                  )}
                  {activeEvent.detected_objects?.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Tag className="mr-1 h-3.5 w-3.5 text-muted-foreground" />
                      {activeEvent.detected_objects.map((obj) => (
                        <span
                          key={obj}
                          className="rounded-lg border border-[#EAE9F2] bg-[#F7F6FC] px-2.5 py-0.5 text-xs font-medium text-[#46465E]"
                        >
                          {obj}
                        </span>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            )}
          </div>

          {/* Metadata & Timeline Events Column */}
          <div className="space-y-4 lg:col-span-4">
            {!settings.useMockData && videoId && activeVideo && !counts && (
              <Card className="border-[#EAE9F2] shadow-xs">
                <CardContent className="space-y-2 pt-5 text-sm">
                  {['Queued', 'Processing'].includes(activeVideo.status) ? (
                    <p>Tracking people and objects… {activeVideo.progress}%</p>
                  ) : (
                    <>
                      <p className="text-muted-foreground">
                        {activeVideo.status === 'Failed' ? 'Processing failed.' : 'No track counts are available for this recording.'}
                        {' '}Reprocess to generate tracks and refresh the indexed events.
                      </p>
                      <Button size="sm" variant="outline" onClick={reprocess} disabled={queueing}>
                        {queueing ? 'Queueing…' : 'Reprocess video'}
                      </Button>
                    </>
                  )}
                </CardContent>
              </Card>
            )}
            {counts && (
              <Card className="border-[#EAE9F2] shadow-xs">
                <CardHeader className="pb-2">
                  <CardTitle className="text-[15px]">Tracks in full recording</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2">
                  <p className="text-sm font-medium">{trackSummary(counts)}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(counts).filter(([name]) => name !== 'person').map(([name, count]) => (
                      <Badge key={name} variant="secondary">{name} × {count}</Badge>
                    ))}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Each confirmed track counts once across all events. Long gaps can split a track.
                  </p>
                  {videoId && !settings.useMockData && (
                    <Button size="sm" variant="outline" onClick={reprocess} disabled={queueing}>
                      {queueing ? 'Queueing…' : 'Reprocess video'}
                    </Button>
                  )}
                </CardContent>
              </Card>
            )}
            <Card className="border-[#EAE9F2] shadow-xs">
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="text-[15px]">Source Information</CardTitle>
                  {activeVideo && <VideoStatusBadge status={activeVideo.status} />}
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-[13px]">
                <div className="flex items-start gap-2.5">
                  <FileVideo className="mt-0.5 h-4 w-4 shrink-0 text-lavender-500" />
                  <div className="min-w-0">
                    <p className="text-[11px] text-muted-foreground">Source Video</p>
                    <p className="break-all font-medium text-[#1D1D2D]">
                      {activeEvent?.video_filename || activeVideo?.filename}
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-2.5">
                  <Camera className="mt-0.5 h-4 w-4 shrink-0 text-lavender-500" />
                  <div>
                    <p className="text-[11px] text-muted-foreground">Camera</p>
                    <p className="font-medium text-[#1D1D2D]">
                      {activeEvent?.camera_name || activeVideo?.camera_name}
                    </p>
                    <p className="font-mono text-[11px] text-muted-foreground">
                      {activeEvent?.camera_id || activeVideo?.camera_id}
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-2.5">
                  <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-lavender-500" />
                  <div>
                    <p className="text-[11px] text-muted-foreground">Location</p>
                    <p className="font-medium text-[#1D1D2D]">
                      {activeEvent?.location || activeVideo?.location || '—'}
                    </p>
                  </div>
                </div>

                {activeEvent && (
                  <div className="flex items-start gap-2.5">
                    <Clock3 className="mt-0.5 h-4 w-4 shrink-0 text-lavender-500" />
                    <div>
                      <p className="text-[11px] text-muted-foreground">Relevant Timestamp</p>
                      <p className="font-mono font-medium text-lavender-700">
                        {formatTimestampLabel(activeEvent.timestamp_sec)}
                        {activeEvent.end_timestamp_sec != null &&
                          ` – ${formatTimestampLabel(activeEvent.end_timestamp_sec)}`}
                      </p>
                    </div>
                  </div>
                )}

                {activeVideo && (
                  <div className="flex items-start gap-2.5">
                    <Calendar className="mt-0.5 h-4 w-4 shrink-0 text-lavender-500" />
                    <div>
                      <p className="text-[11px] text-muted-foreground">Recorded / File Info</p>
                      <p className="font-medium text-[#1D1D2D]">
                        {formatDateTime(activeVideo.recorded_at)}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {activeVideo.format} · {formatFileSize(activeVideo.file_size_bytes)} ·{' '}
                        {formatDuration(activeVideo.duration_sec)}
                      </p>
                    </div>
                  </div>
                )}

                {activeEvent?.global_track_id && (
                  <div className="rounded-xl bg-[#F7F6FC] p-2.5">
                    <p className="text-[10.5px] font-medium uppercase tracking-wider text-muted-foreground">
                      Track Identifier
                    </p>
                    <p className="mt-0.5 break-all font-mono text-[11px] text-[#35354C]">
                      {activeEvent.global_track_id}
                    </p>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Other Events in Same Recording */}
            {relatedEvents.length > 0 && (
              <Card className="border-[#EAE9F2] shadow-xs">
                <CardHeader className="pb-2.5">
                  <CardTitle className="text-[14px]">
                    Indexed Events in Clip ({relatedEvents.length})
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2">
                  {relatedEvents.map((evt) => {
                    const isSelected = String(activeEvent?.event_id) === String(evt.event_id)
                    return (
                      <button
                        key={evt.event_id}
                        type="button"
                        onClick={() => navigate(`/evidence/${evt.event_id}`)}
                        className={cn(
                          'flex w-full flex-col gap-1 rounded-xl border p-2.5 text-left transition-colors',
                          isSelected
                            ? 'border-lavender-300 bg-lavender-50/75'
                            : 'border-[#EFEFF5] bg-[#FAFAFD] hover:border-lavender-200 hover:bg-white'
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-semibold text-lavender-700">
                            {formatTimestampLabel(evt.timestamp_sec)}
                          </span>
                          <EventTypeBadge eventType={evt.event_type} />
                        </div>
                        <p className="line-clamp-2 text-[12px] text-[#38384F]">
                          {getEventDisplaySummary(evt)}
                        </p>
                      </button>
                    )
                  })}
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
