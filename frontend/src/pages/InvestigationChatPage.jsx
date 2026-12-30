import React, { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowUp, Upload, Video, ChevronDown, Play, Users, Clock3, SquarePen } from 'lucide-react'
import { useTracer, pending } from '@/context/TracerContext'
import { Moments, ChatPlayer } from '@/components/shared/Moment'
import { sourceFor } from '@/lib/moments'
import { UploadForm } from '@/pages/VideoUploadPage'
import { formatDuration } from '@/lib/utils'

import { Aperture } from '@/components/shared/Aperture'

export function InvestigationChatPage() {
  const { active, investigations, ask, searching, videos, offline } = useTracer()
  const location = useLocation()
  const chat = investigations.find((i) => i.id === active)
  const [text, setText] = useState('')
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const videoId = chat?.video_id || params.get('video')
  const video = videos.find((v) => v.video_id === videoId)
  const scope = chat?.camera_scope || params.get('camera') || 'all'
  const waiting = video && pending(video)
  const blocked = videoId && video?.status !== 'Completed'
  const unavailable = blocked && !waiting

  const title = video?.title || video?.filename || chat?.video_title
  const contextValue = videoId ? 'video:' + videoId : scope === 'all' ? 'all' : 'camera:' + scope
  function changeSource(value) {
    const [kind, id] = value.split(':')
    navigate(kind === 'all' ? '/' : '/?' + kind + '=' + encodeURIComponent(id))
  }
  const [hint, setHint] = useState('')
  const [selection, setSelection] = useState(null)
  const trigger = useRef(null)
  const preview =
    active && selection?.chatId === active ? sourceFor(selection.result, videos) : null
  function jump(result, seconds, button) {
    trigger.current = button
    setSelection({ result, seconds, chatId: active })
  }
  function closePlayer() {
    setSelection(null)
    trigger.current?.focus({ preventScroll: true })
  }
  useEffect(() => {
    setSelection(null)
  }, [active])
  useEffect(() => {
    if (!preview) return
    trigger.current?.scrollIntoView({ block: 'nearest' })
    function escape(event) {
      if (event.key === 'Escape' && !document.fullscreenElement) closePlayer()
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [selection, preview?.video_id])
  const latest = useRef()
  const input = useRef()
  const previousChat = useRef()
  const lastIndex = (chat?.messages.length || 0) - 1
  const ready = videos.filter((v) => v.status === 'Completed')
  const firstUpload = !chat && !videoId && !videos.length
  const cameras = new Map(ready.map((v) => [v.camera_id, v.camera_name]))
  const camera = videoId ? 'all' : scope
  useEffect(() => {
    if (!chat) return
    const motion = window.matchMedia('(prefers-reduced-motion: no-preference)').matches
    latest.current?.scrollIntoView({
      block: 'start',
      behavior: previousChat.current === active && motion ? 'smooth' : 'instant',
    })
    previousChat.current = active
  }, [active, lastIndex])
  useEffect(() => {
    if (active || location.state?.reset) setText('')
    setHint('')
  }, [active, location.key])
  function submit(e, question = text) {
    e.preventDefault()
    if (!question.trim() || searching || blocked) return
    if (offline) return setHint('Reconnect to search your videos.')
    if (!ready.length)
      return setHint(
        videos.some(pending)
          ? 'Search will be available when processing finishes.'
          : 'Upload a video to start searching.',
      )
    ask(question.trim(), camera, videoId)
    if (window.matchMedia('(pointer:fine)').matches) input.current?.focus({ preventScroll: true })
    setText('')
    setHint('')
  }
  return (
    <section className={'chat ' + (chat ? (preview ? 'with-player' : 'thread') : 'welcome')}>
      {chat && (
        <header className="chat-top flex items-center justify-between gap-3 border-b py-4 px-6 md:px-14 text-sm">
          {preview ? (
            <span className="truncate font-medium">{chat.title}</span>
          ) : video ? (
            <Link
              className="chat-source flex items-center gap-2 truncate font-medium"
              to={'/videos/' + videoId + '?chat=' + active}
            >
              <Video size={17} />
              <span className="truncate">{title}</span>
            </Link>
          ) : (
            <span className="truncate">{title || cameras.get(scope) || 'All videos'}</span>
          )}
          {video && (
            <Link className="fresh-chat shrink-0" to={'/?video=' + videoId}>
              <SquarePen size={15} />
              New chat
            </Link>
          )}
        </header>
      )}
      {preview && (
        <ChatPlayer
          key={preview.video_id}
          selection={selection}
          video={preview}
          onClose={closePlayer}
        />
      )}
      {chat ? (
        <div className="chat-log overflow-y-auto flex-1 px-5">
          <div
            key={active}
            className="conversation py-8 mx-auto space-y-7 messages"
            role="log"
            aria-label="Questions and answers"
          >
            {chat.messages.map((m, n) =>
              m.role === 'user' ? (
                <p
                  key={n}
                  ref={n === lastIndex ? latest : null}
                  className="question ml-auto max-w-[85%] w-fit bg-[#f2effc] px-5 py-3 rounded-2xl whitespace-pre-wrap break-words"
                >
                  {m.content}
                </p>
              ) : (
                <div key={n} className="reply" ref={n === lastIndex ? latest : null}>
                  <div className="answer-text flex items-start gap-3">
                    <Aperture size={26} />
                    <p>{m.content}</p>
                  </div>
                  <Moments
                    results={m.results}
                    videos={videos}
                    showTitle={!videoId}
                    selection={preview ? selection : null}
                    onJump={jump}
                  />
                </div>
              ),
            )}
            {searching === active && (
              <div role="status" className="searching">
                <span aria-hidden="true">
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                </span>
                {videoId ? 'Checking this video…' : 'Searching videos…'}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="text-center">
          <div className="panorama" aria-hidden="true" />
          <div className={'hero-mark' + (waiting ? ' processing' : '')}>
            {waiting ? (
              <Aperture size={62} />
            ) : (
              <span className="film-mark" aria-hidden="true">
                <i />
                <i />
                <i>
                  <Play fill="currentColor" size={26} />
                </i>
              </span>
            )}
          </div>
          <h1 key={blocked ? 'pending' : 'ready'}>
            {firstUpload ? (
              <>
                Ask about <em>a video</em>
              </>
            ) : waiting ? (
              'Processing video…'
            ) : blocked ? (
              'Video unavailable'
            ) : videoId ? (
              <>
                Ask about <em>this video</em>
              </>
            ) : (
              <>
                Ask about <em>your videos</em>
              </>
            )}
          </h1>
          {unavailable && (
            <p className="truncate mx-auto max-w-[80%] -mt-4 mb-6 text-muted-foreground">{title}</p>
          )}
        </div>
      )}
      <div className="composer-wrap conversation mx-auto px-4 sm:px-0 pb-6">
        {firstUpload ? (
          <div className="upload-panel first-upload">
            <UploadForm />
          </div>
        ) : unavailable ? (
          <div className="text-center text-sm space-y-4">
            <p role="alert">
              {video
                ? 'Processing failed. Open the video to try again.'
                : 'This recording is unavailable. Choose another video.'}
            </p>
            <Link
              className="inline-block text-violet-700"
              to={video ? '/videos/' + videoId : '/videos'}
            >
              {video ? 'Open video' : 'View videos'}
            </Link>
          </div>
        ) : (
          <>
            {waiting && (
              <div className="processing-line" role="status">
                <div className="flex justify-between items-center gap-3">
                  <span className="truncate">{title}</span>
                  <span className="shrink-0 tabular-nums">
                    {video.status === 'Processing' ? video.progress + '%' : 'In queue'}
                  </span>
                </div>
                <progress
                  className="w-full"
                  aria-label="Processing video"
                  value={video.status === 'Processing' ? video.progress : undefined}
                  max={100}
                />
              </div>
            )}
            <form
              className={chat ? 'composer follow-up' : 'composer'}
              data-waiting={!!waiting}
              onSubmit={submit}
            >
              <textarea
                ref={input}
                rows={chat ? 1 : 2}
                aria-label="Ask a question"
                placeholder={
                  waiting
                    ? 'Draft a question while the video processes…'
                    : chat
                      ? 'Ask another question…'
                      : videoId
                        ? 'What would you like to know?'
                        : 'Ask about a person, object or event…'
                }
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
                {!chat && !videoId && (
                  <Link to="/upload" className="attach">
                    <Upload size={16} />
                    Upload video
                  </Link>
                )}
                {!chat && !waiting && ready.length > 0 && (
                  <label className="source relative flex items-center gap-1.5 text-sm min-w-0">
                    {video ? (
                      <span className="source-thumb" key={videoId}>
                        {video.thumbnail_url ? (
                          <img
                            src={video.thumbnail_url}
                            alt=""
                            onError={(e) => (e.currentTarget.hidden = true)}
                          />
                        ) : null}
                        <Play size={12} fill="currentColor" />
                      </span>
                    ) : (
                      <Video size={17} />
                    )}
                    <span className="truncate">{title || cameras.get(camera) || 'All videos'}</span>
                    {video?.duration_sec > 0 && (
                      <span className="source-time">{formatDuration(video.duration_sec)}</span>
                    )}
                    <ChevronDown size={15} />
                    <select
                      className="absolute inset-0 opacity-0 w-full cursor-pointer"
                      aria-label="Search in"
                      value={contextValue}
                      onChange={(e) => changeSource(e.target.value)}
                    >
                      <option value="all">All videos</option>
                      <optgroup label="Videos">
                        {ready.map((v) => (
                          <option key={v.video_id} value={'video:' + v.video_id}>
                            {v.title || v.filename} · {v.camera_name} ·{' '}
                            {new Date(v.uploaded_at).toLocaleString()}
                          </option>
                        ))}
                      </optgroup>
                      {cameras.size > 1 && (
                        <optgroup label="Cameras">
                          {Array.from(cameras, ([id, name]) => (
                            <option value={id} key={id}>
                              {name}
                            </option>
                          ))}
                        </optgroup>
                      )}
                    </select>
                  </label>
                )}
                {waiting && (
                  <span className="text-sm text-muted-foreground" role="status">
                    Send when processing finishes
                  </span>
                )}
                <button
                  className="send"
                  disabled={!text.trim() || !!searching || !!blocked}
                  aria-label="Send question"
                >
                  <ArrowUp size={21} />
                </button>
              </div>
            </form>
            {!chat && video && !waiting && (
              <div className="suggestions flex flex-wrap gap-2 justify-center mt-5">
                {['What happened in this video?', 'How many people were detected?'].map((q, i) => (
                  <button
                    key={q}
                    className="prompt"
                    disabled={!!searching}
                    onClick={(e) => submit(e, q)}
                  >
                    {i === 0 ? <Clock3 size={15} /> : <Users size={15} />}
                    {q}
                  </button>
                ))}
              </div>
            )}
          </>
        )}
        {hint && (!ready.length || offline) && (
          <p role="alert" className="text-sm mt-4 text-center text-muted-foreground">
            {hint}
          </p>
        )}
      </div>
    </section>
  )
}
