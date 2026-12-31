import React, { useState, useEffect, useRef } from 'react'
import { Link, useParams, useSearchParams, Navigate } from 'react-router-dom'
import { ChatMessages } from '@/components/shared/ChatMessages'
import { playMoment } from '@/lib/moments'
import {
  ArrowUp,
  ChevronLeft,
  ChevronDown,
  Play,
  Users,
  Clock3,
  Scan,
  MessageCircle,
} from 'lucide-react'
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
  return <VideoDetails key={videoId || eventId} />
}
function VideoDetails() {
  const { videoId, eventId } = useParams()
  const { videos, refresh, offline, investigations, active, searching, ask } = useTracer()
  const [params] = useSearchParams()
  const player = useRef()
  const [question, setQuestion] = useState('')
  const [selection, setSelection] = useState(null)
  const [attempt, retry] = useState(0)
  const latest = useRef()
  const log = useRef()
  const chat = investigations.find((i) => i.id === active && i.video_id === videoId)
  useEffect(() => {
    if (latest.current && log.current) log.current.scrollTop = latest.current.offsetTop - 14
  }, [chat?.messages.length, chat?.id])
  function jump(result, seconds) {
    const media = player.current
    if (!media || !media.readyState || !playMoment(media, seconds)) {
      toast.error('This moment is unavailable.')
      return
    }
    setSelection({ result, seconds })
    media.scrollIntoView({ block: 'nearest' })
  }
  function send(text) {
    if (!text.trim() || searching || offline || video?.status !== 'Completed') return
    ask(text.trim(), 'all', videoId, { inPlayer: true })
    setQuestion('')
  }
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
  const ready = video?.status === 'Completed'
  const title = video?.title || video?.filename
  const playable = video?.video_url && !failed
  return (
    <div className="page collection watch-page">
      <div className="wrap player">
        <nav className="flex items-center justify-between text-sm text-muted-foreground mb-5">
          <Link to="/videos" className="inline-flex items-center gap-1">
            <ChevronLeft size={16} /> Videos
          </Link>
          {active && (
            <Link className="fresh-chat" to={'/?chat=' + active}>
              <MessageCircle size={15} />
              Open chat
            </Link>
          )}
        </nav>
        {!video ? (
          <p>Video unavailable.</p>
        ) : (
          <>
            <header className="watch-title">
              <h1>{title}</h1>
              <p>
                {[
                  video.camera_name,
                  formatDateTime(video.recorded_at || video.uploaded_at),
                  video.duration_sec > 0 && formatTimestampLabel(video.duration_sec),
                ]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
            </header>
            <div className="watch-grid">
              <div className="screen relative bg-black overflow-hidden text-white">
                {playable ? (
                  <>
                    <video
                      key={attempt}
                      ref={player}
                      controls
                      playsInline
                      aria-label={title}
                      poster={video.thumbnail_url || undefined}
                      autoPlay={params.get('autoplay') === '1'}
                      src={video.video_url}
                      onLoadedMetadata={(e) => {
                        const t = Number(params.get('t'))
                        if (t > 0 && t < e.target.duration) e.target.currentTime = t
                      }}
                      onWaiting={() => setBusy(true)}
                      onLoadedData={() => setBusy(false)}
                      onCanPlay={() => setBusy(false)}
                      onPlaying={() => setBusy(false)}
                      onError={() => setFailed(true)}
                    />
                    {busy && (
                      <div className="absolute inset-0 pointer-events-none grid place-items-center">
                        <Busy>Loading video…</Busy>
                      </div>
                    )}
                    {ready && overlay && <TrackOverlay video={video} videoRef={player} visible />}
                  </>
                ) : (
                  <div className="text-center text-sm">
                    Playback unavailable.
                    {video.video_url && (
                      <button
                        className="block mx-auto mt-2 underline"
                        onClick={() => {
                          setBusy(true)
                          setFailed(false)
                          retry((n) => n + 1)
                        }}
                      >
                        Try again
                      </button>
                    )}
                  </div>
                )}
              </div>
              <section className="watch-chat" aria-label="Ask about this video">
                {chat ? (
                  <div
                    ref={log}
                    role="log"
                    aria-label="Questions and answers"
                    className="messages space-y-5"
                  >
                    <ChatMessages
                      chat={chat}
                      videos={[video]}
                      videoId={videoId}
                      latest={latest}
                      selection={selection}
                      jump={jump}
                      loading={searching === active}
                    />
                  </div>
                ) : (
                  <div className="watch-start">
                    <h2>
                      Ask about <em>this video</em>
                    </h2>
                    {ready && (
                      <>
                        <button
                          disabled={!!searching || offline}
                          onClick={() => send('What happened in this video?')}
                        >
                          <Clock3 size={16} />
                          What happened in this video?
                        </button>
                        <button
                          disabled={!!searching || offline}
                          onClick={() => send('How many people were detected?')}
                        >
                          <Users size={16} />
                          How many people were detected?
                        </button>
                      </>
                    )}
                  </div>
                )}
                {!ready && (
                  <div className="watch-status" role="status">
                    <VideoStatus video={video} />
                    {pending(video) ? (
                      <p>You can send questions when processing finishes.</p>
                    ) : (
                      <button disabled={queueing || offline} onClick={restart}>
                        {queueing ? 'Starting…' : 'Retry processing'}
                      </button>
                    )}
                  </div>
                )}
                {offline && <p className="watch-status">Reconnect to ask a question.</p>}
                {searching && searching !== active && <Busy>Finishing your last question…</Busy>}
                {(ready || pending(video)) && (
                  <form
                    className="watch-input"
                    onSubmit={(e) => {
                      e.preventDefault()
                      send(question)
                    }}
                  >
                    <input
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      aria-label="Ask a question"
                      placeholder={
                        !ready ? 'Draft a question…' : chat ? 'Ask a follow-up…' : 'Ask a question…'
                      }
                    />
                    <button
                      className="send"
                      aria-label="Send question"
                      disabled={!ready || offline || !!searching || !question.trim()}
                    >
                      <ArrowUp size={20} />
                    </button>
                  </form>
                )}
              </section>
              {ready && (
                <section className="watch-tools">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    {video.track_counts && (
                      <>
                        <span>{trackSummary(video.track_counts)}</span>
                        {playable && (
                          <button
                            className="tracking-toggle"
                            aria-pressed={overlay}
                            onClick={() => setOverlay(!overlay)}
                          >
                            <Scan size={16} />
                            {overlay ? 'Hide tracking boxes' : 'Show tracking boxes'}
                          </button>
                        )}
                      </>
                    )}
                  </div>
                  <details>
                    <summary className="flex items-center gap-2">
                      Detected events <ChevronDown size={16} className="ml-auto" />
                    </summary>
                    {events === undefined ? (
                      <Busy>Loading events…</Busy>
                    ) : events === null ? (
                      <p>Couldn’t load events.</p>
                    ) : events.length ? (
                      <div className="event-list">
                        {events
                          .slice()
                          .sort((a, b) => a.timestamp_sec - b.timestamp_sec)
                          .map((e) => (
                            <div key={e.event_id} className="flex items-center gap-2">
                            {e.crop_url && (
                              <a href={e.crop_url} target="_blank" rel="noreferrer"
                                 className="shrink-0" title={`Open close-up at ${formatTimestampLabel(e.photo_offset_sec)}`}>
                                <img loading="lazy" src={e.crop_url} alt={`Open ${e.primary_class} close-up`}
                                     className="h-16 w-14 rounded object-contain bg-black/10" />
                              </a>
                            )}
                            <button
                              className="row w-full min-w-0 text-left"
                              disabled={!playable || busy}
                              aria-pressed={selection?.result === e}
                              onClick={() => jump(e, e.timestamp_sec)}
                            >
                              <span className="inline-flex items-center gap-1">
                                <Play size={11} fill="currentColor" />
                                {formatTimestampLabel(e.timestamp_sec)}
                              </span>
                              {e.vlm_caption ||
                                [e.primary_class, e.event_type, e.zone_name]
                                  .filter(Boolean)
                                  .join(' · ')
                                  .replaceAll('_', ' ')}
                            </button>
                            {e.snapshot_url && (
                              <a href={e.snapshot_url} target="_blank" rel="noreferrer"
                                 className="shrink-0 text-xs underline">Full frame</a>
                            )}
                            </div>
                          ))}
                        {events.length === 500 && <small>Showing the latest 500 events.</small>}
                      </div>
                    ) : (
                      <p>No events detected.</p>
                    )}
                    <button
                      className="mt-4 text-sm text-violet-700"
                      onClick={restart}
                      disabled={queueing || offline}
                    >
                      {queueing ? <Busy>Starting…</Busy> : 'Reprocess video'}
                    </button>
                  </details>
                </section>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
