import React, { useState, useEffect, useRef } from 'react'
import { Link, useParams, useSearchParams, Navigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { MessageCircle, ChevronLeft } from 'lucide-react'
import { toast } from 'sonner'
import { useTracer, pending } from '@/context/TracerContext'
import { Busy, VideoStatus } from '@/components/layout/AppShell'
import { TrackOverlay } from '@/components/shared/TrackOverlay'
import { reprocessVideo } from '@/services/videosService'
import { getEvidenceById, listEvidence } from '@/services/evidenceService'
import { trackSummary } from '@/lib/tracks'
import { formatDateTime, formatTimestampLabel } from '@/lib/utils'

export function VideoPlayerPage() {
  const { videoId, eventId } = useParams()
  const { videos, refresh, offline } = useTracer()
  const [params] = useSearchParams()
  const player = useRef()
  const [overlay, setOverlay] = useState(false)
  const [busy, setBusy] = useState(true)
  const [failed, setFailed] = useState(false)
  const [queueing, setQueueing] = useState(false)
  const [events, setEvents] = useState()
  const [source, setSource] = useState()
  const video = videos.find((v) => v.video_id === videoId)
  useEffect(() => {
    let current = true
    if (eventId)
      getEvidenceById(eventId)
        .then((r) => {
          if (current) setSource(r.data)
        })
        .catch(() => {
          if (current) setSource(null)
        })
    else if (video?.status === 'Completed') {
      setEvents(undefined)
      listEvidence({ videoId })
        .then((r) => {
          if (current) setEvents(r.data.filter((e) => !e.is_mock && e.timestamp_sec != null))
        })
        .catch(() => {
          if (current) setEvents(null)
        })
    }
    return () => {
      current = false
    }
  }, [videoId, eventId, video?.status, video?.session_id])
  async function restart() {
    setQueueing(true)
    try {
      await reprocessVideo(videoId)
      await refresh()
    } catch {
      toast.error('Could not restart processing. Try again.')
    } finally {
      setQueueing(false)
    }
  }
  if (eventId && source === undefined)
    return (
      <div className="empty">
        <Busy>Finding video…</Busy>
      </div>
    )
  if (source?.video_id)
    return (
      <Navigate
        replace
        to={
          '/videos/' +
          source.video_id +
          (source.timestamp_sec == null ? '' : '?t=' + source.timestamp_sec)
        }
      />
    )
  return (
    <div className="page">
      <div className="wrap player">
        <div className="flex items-center justify-between gap-2 mb-6">
          <Link
            className="inline-flex items-center text-sm text-muted-foreground"
            to={params.has('chat') ? '/?chat=' + params.get('chat') : '/videos'}
          >
            <ChevronLeft size={16} /> {params.has('chat') ? 'Back to chat' : 'Videos'}
          </Link>
          {video?.status === 'Completed' && (
            <Button asChild variant="secondary">
              <Link to={'/?video=' + videoId}>
                <MessageCircle />
                Ask a question
              </Link>
            </Button>
          )}
        </div>
        {!video ? (
          <p>Video unavailable.</p>
        ) : (
          <>
            <h1 className="break-words !mb-1">{video.title || video.filename}</h1>
            <p className="text-sm text-muted-foreground mb-6">
              {video.camera_name} · {formatDateTime(video.recorded_at || video.uploaded_at)}
            </p>
            <div className="screen relative rounded-2xl bg-black overflow-hidden text-white">
              {video.video_url && !failed ? (
                <>
                  <video
                    ref={player}
                    className="w-full aspect-video max-h-[58vh]"
                    controls
                    playsInline
                    autoPlay={params.get('autoplay') === '1'}
                    src={video.video_url}
                    onLoadedMetadata={(e) => {
                      const t = Number(params.get('t'))
                      if (t > 0 && t < e.target.duration) e.target.currentTime = t
                    }}
                    onWaiting={() => setBusy(true)}
                    onCanPlay={() => setBusy(false)}
                    onPlaying={() => setBusy(false)}
                    onError={() => setFailed(true)}
                  />
                  {busy && (
                    <div className="absolute inset-0 pointer-events-none grid place-items-center">
                      <Busy>Loading video…</Busy>
                    </div>
                  )}
                  {overlay && <TrackOverlay video={video} videoRef={player} visible />}
                </>
              ) : (
                <p className="empty !text-white">Playback unavailable.</p>
              )}
            </div>
            <div className="player-detail flex gap-4 flex-wrap items-center justify-between my-5 text-sm">
              {video.track_counts && video.status === 'Completed' ? (
                <>
                  <span>{trackSummary(video.track_counts)}</span>
                  <label className="flex gap-2">
                    <input
                      type="checkbox"
                      checked={overlay}
                      onChange={(e) => setOverlay(e.target.checked)}
                    />
                    Show tracking boxes
                  </label>
                </>
              ) : (
                <VideoStatus video={video} />
              )}
            </div>
            {video.status === 'Completed' &&
              (events === undefined ? (
                <Busy>Loading events…</Busy>
              ) : events === null ? (
                <p>Couldn’t load events.</p>
              ) : events.length ? (
                <details open>
                  <summary>Detected events</summary>
                  {events
                    .slice()
                    .sort((a, b) => a.timestamp_sec - b.timestamp_sec)
                    .map((e) => (
                      <button
                        className="row w-full text-left"
                        key={e.event_id}
                        onClick={() => {
                          if (player.current) {
                            player.current.currentTime = e.timestamp_sec
                            player.current.play().catch(() => {})
                          }
                        }}
                      >
                        <span className="text-violet-700 tabular-nums">
                          {formatTimestampLabel(e.timestamp_sec)}
                        </span>
                        {e.vlm_caption ||
                          [e.primary_class, e.event_type, e.zone_name]
                            .filter(Boolean)
                            .join(' · ')
                            .replaceAll('_', ' ')}
                      </button>
                    ))}
                  {events.length === 500 && <small>Showing the latest 500 events.</small>}
                </details>
              ) : (
                <p>No events detected.</p>
              ))}
            {!pending(video) && (
              <button
                disabled={queueing || offline}
                className="text-sm mt-6 text-violet-700"
                onClick={restart}
              >
                {queueing ? (
                  <Busy>Starting…</Busy>
                ) : video.status === 'Failed' ? (
                  'Try again'
                ) : (
                  'Reprocess video'
                )}
              </button>
            )}
          </>
        )}
      </div>
    </div>
  )
}
