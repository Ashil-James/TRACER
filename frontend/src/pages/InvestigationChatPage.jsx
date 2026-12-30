import React, { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ArrowUp, Upload, Video, ChevronDown, Play } from 'lucide-react'
import { useTracer, pending } from '@/context/TracerContext'
import { formatTimestampLabel } from '@/lib/utils'
import { Busy } from '@/components/layout/AppShell'

function Frames() {
  return (
    <div className="frames" aria-hidden="true">
      <i />
      <i />
      <i>
        <Play size={29} fill="white" strokeWidth={1} />
      </i>
    </div>
  )
}
export function InvestigationChatPage() {
  const { active, investigations, ask, searching, videos, offline } = useTracer()
  const location = useLocation()
  const chat = investigations.find((i) => i.id === active)
  const [text, setText] = useState('')
  const [scope, setScope] = useState(chat?.camera_scope || 'all')
  const [hint, setHint] = useState('')
  const bottom = useRef()
  const ready = videos.filter((v) => v.status === 'Completed')
  const cameras = new Map(ready.map((v) => [v.camera_id, v.camera_name]))
  const camera = cameras.has(scope) ? scope : 'all'
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: 'end' })
  }, [chat, searching])
  useEffect(() => {
    setScope(chat?.camera_scope || 'all')
    setText('')
    setHint('')
  }, [active, location.key])
  function submit(e) {
    e.preventDefault()
    if (!text.trim() || searching) return
    if (offline) return setHint('Reconnect to search your videos.')
    if (!ready.length)
      return setHint(
        videos.some(pending)
          ? 'Search will be available when processing finishes.'
          : 'Upload a video to start searching.',
      )
    ask(text.trim(), camera)
    setText('')
    setHint('')
  }
  return (
    <section className={'chat ' + (chat ? '' : 'welcome')}>
      {chat ? (
        <div className="overflow-y-auto flex-1 px-5">
          <div className="conversation py-10 mx-auto space-y-7">
            {chat.messages.map((m, n) =>
              m.role === 'user' ? (
                <p
                  key={n}
                  className="ml-auto max-w-[85%] w-fit bg-[#f2effc] px-5 py-3 rounded-2xl whitespace-pre-wrap break-words"
                >
                  {m.content}
                </p>
              ) : (
                <div key={n}>
                  <p>{m.content}</p>
                  {m.results?.map((r) =>
                    videos.some((v) => v.video_id === r.video_id) ? (
                      <Link
                        className="row"
                        key={r.event_id}
                        to={'/videos/' + r.video_id + '?t=' + r.timestamp_sec + '&autoplay=1'}
                      >
                        <Play size={15} />
                        <span className="truncate flex-1">
                          {r.video_title || r.camera_name} ·{' '}
                          {[r.primary_class, r.event_type?.replaceAll('_', ' ')]
                            .filter(Boolean)
                            .join(' ')}
                        </span>
                        {formatTimestampLabel(r.timestamp_sec)}
                      </Link>
                    ) : (
                      <p key={r.event_id} className="text-muted-foreground text-sm">
                        Video unavailable
                      </p>
                    ),
                  )}
                </div>
              ),
            )}
            {searching === active && <Busy>Searching videos…</Busy>}
            <div ref={bottom} />
          </div>
        </div>
      ) : (
        <div className="text-center">
          <Frames />
          <h1>What would you like to find?</h1>
        </div>
      )}
      <div className="conversation mx-auto px-4 sm:px-0 pb-6">
        <form className="composer" onSubmit={submit}>
          <textarea
            rows={2}
            aria-label="Search videos"
            placeholder="Describe a person, object or event…"
            value={text}
            onChange={(e) => {
              setText(e.target.value)
              setHint('')
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e)
            }}
          />
          <div className="flex items-center gap-3">
            <Link to="/upload" className="attach">
              <Upload size={16} />
              Upload video
            </Link>
            {cameras.size > 1 && (
              <label className="relative flex items-center gap-1 text-sm min-w-0 text-muted-foreground">
                <Video size={17} />
                <span className="truncate">{cameras.get(camera) || 'All cameras'}</span>
                <ChevronDown size={15} />
                <select
                  className="absolute inset-0 opacity-0 w-full cursor-pointer"
                  aria-label="Camera"
                  value={camera}
                  onChange={(e) => setScope(e.target.value)}
                >
                  <option value="all">All cameras</option>
                  {Array.from(cameras, ([id, name]) => (
                    <option value={id} key={id}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button className="send" disabled={!text.trim() || !!searching} aria-label="Search">
              <ArrowUp size={21} />
            </button>
          </div>
        </form>
        {hint && (!ready.length || offline) && (
          <p role="alert" className="text-sm mt-4 text-center text-muted-foreground">
            {hint}
          </p>
        )}
      </div>
    </section>
  )
}
