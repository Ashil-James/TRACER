import React, { useState } from 'react'
import { Link, NavLink, useNavigate, useLocation } from 'react-router-dom'
import {
  History,
  Video,
  Plus,
  Menu,
  X,
  LoaderCircle,
  CloudOff,
  MessageSquare,
  PanelLeft,
} from 'lucide-react'
import { Aperture } from '@/components/shared/Aperture'
import { useTracer, pending } from '@/context/TracerContext'

export function Busy({ children }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm">
      <LoaderCircle size={17} className="motion-safe:animate-spin" />
      {children}
    </span>
  )
}
export function VideoStatus({ video }) {
  if (pending(video))
    return (
      <Busy>
        {video.status === 'Processing'
          ? 'Processing ' + video.progress + '%'
          : 'Waiting to process'}
      </Busy>
    )
  return video.status === 'Completed' ? (
    <span className="ready">Ready</span>
  ) : (
    <span className="text-red-700">Processing failed</span>
  )
}
function Brand() {
  return (
    <span className="flex items-center gap-2.5 font-bold tracking-[-.05em] text-[23px]">
      <Aperture />
      Tracer
    </span>
  )
}
export function AppShell({ children }) {
  const { loading, retrying, offline, refresh, active, investigations, videos, upload } =
    useTracer()
  const [open, setOpen] = useState(false)
  const [hidden, setHidden] = useState(false)
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  const current = pathname === '/' ? new URLSearchParams(search).get('video') : null
  const working = videos.filter((v) => pending(v) && v.video_id !== current)
  const showUpload =
    upload && pathname !== '/upload' && !(pathname === '/' && !videos.length && !search)
  function go(id) {
    navigate(id ? '/?chat=' + id : '/', { state: { reset: true } })
    setOpen(false)
  }
  if (loading)
    return (
      <main className="startup grid h-dvh place-content-center justify-items-center gap-6">
        <Brand />
        <Busy>Loading videos…</Busy>
      </main>
    )
  return (
    <div className="flex h-dvh overflow-hidden">
      {open && (
        <button
          aria-label="Close menu"
          className="fixed inset-0 bg-black/20 z-20 md:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <aside data-open={open}
        className={'rail ' + (open ? 'flex' : 'hidden') + (hidden ? ' md:hidden' : ' md:flex')}
      >
        <div className="flex items-center justify-between px-2 mb-8">
          <Brand />
          <button className="icon md:hidden" aria-label="Close" onClick={() => setOpen(false)}>
            <X size={18} />
          </button>
          <button
            className="icon hidden md:grid"
            aria-label="Hide sidebar"
            onClick={() => setHidden(true)}
          >
            <PanelLeft size={18} />
          </button>
        </div>
        <button className="navitem new" onClick={() => go(null)}>
          <Plus />
          New investigation
        </button>
        <NavLink to="/videos" className="navitem" onClick={() => setOpen(false)}>
          <Video />
          Videos
        </NavLink>
        <NavLink to="/history" className="navitem" onClick={() => setOpen(false)}>
          <History />
          History
        </NavLink>
        {investigations.length > 0 && (
          <div className="mt-5 border-t pt-6 overflow-y-auto">
            <h2 className="px-3 text-[13px] font-medium text-muted-foreground mb-2">Recent</h2>
            {investigations.slice(0, 6).map((i) => (
              <button
                key={i.id}
                onClick={() => go(i.id)}
                className="recent"
                aria-current={active === i.id ? 'page' : undefined}
                title={i.title}
              >
                <MessageSquare size={15} />
                <span className="truncate">{i.title}</span>
              </button>
            ))}
          </div>
        )}
      </aside>
      <main className="workspace relative flex flex-1 min-w-0 flex-col">
        <div className="flex md:hidden items-center gap-4 border-b px-4 py-3">
          <button aria-label="Menu" onClick={() => setOpen(true)}>
            <Menu size={21} />
          </button>
          <Brand />
        </div>
        {hidden && (
          <button
            className="hidden md:block absolute z-10 top-3 left-2 icon"
            aria-label="Show sidebar"
            onClick={() => setHidden(false)}
          >
            <PanelLeft size={18} />
          </button>
        )}
        {(offline || showUpload || working.length > 0) && (
          <div className="notice" role="status">
            {offline ? (
              <>
                <CloudOff size={16} />
                Video service unavailable{' '}
                <button className="underline" disabled={retrying} onClick={() => refresh(true)}>
                  {retrying ? 'Reconnecting…' : 'Retry'}
                </button>
              </>
            ) : (
              <Link to="/videos">
                <Busy>
                  {showUpload
                    ? upload.progress === 100
                      ? 'Saving video…'
                      : 'Uploading ' + upload.progress + '%'
                    : working.length === 1
                      ? working[0].title +
                        ' · ' +
                        (working[0].status === 'Processing'
                          ? 'Processing ' + working[0].progress + '%'
                          : 'Waiting to process')
                      : working.length + ' videos processing'}
                </Busy>
              </Link>
            )}
          </div>
        )}
        {children}
      </main>
    </div>
  )
}
