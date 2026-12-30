import React, { useState, useRef } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Play } from 'lucide-react'
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from '@/components/ui/dialog'
import { Busy } from '@/components/layout/AppShell'
import { formatTimestampLabel } from '@/lib/utils'

export function Moment({ result, results, video, chatId, showTitle }) {
  const [selected, setSelected] = useState(result)
  const player = useRef(null)

  const [state, setState] = useState('loading')
  const times = [
    ...new Set(
      results
        .filter((r) => r.video_id === video.video_id && r.session_id === result.session_id)
        .map((r) => r.timestamp_sec),
    ),
  ]
  const selectedTime = formatTimestampLabel(selected.timestamp_sec)

  function seek(timestamp) {
    const target = results.find(
      (r) =>
        r.video_id === video.video_id &&
        r.session_id === result.session_id &&
        r.timestamp_sec === timestamp,
    )
    setSelected(target)
    const el = player.current
    if (el?.readyState >= 1) {
      el.currentTime = timestamp
      el.play().catch(() => {})
    }
  }
  const time = formatTimestampLabel(result.timestamp_sec)
  const title = video.title || video.filename
  const href =
    '/videos/' + video.video_id + '?t=' + result.timestamp_sec + '&autoplay=1&chat=' + chatId
  const label = [result.primary_class, result.event_type?.replaceAll('_', ' ')]
    .filter(Boolean)
    .join(' · ')
  const details = [showTitle && title, result.camera_name, result.zone_name?.replaceAll('_', ' ')]
    .filter(Boolean)
    .join(' · ')
  const body = (
    <>
      <span className="preview">
        {result.thumbnail_url && (
          <img
            loading="lazy"
            alt=""
            src={result.thumbnail_url}
            onError={(e) => (e.currentTarget.hidden = true)}
          />
        )}
        <Play size={14} fill="currentColor" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block capitalize">{label}</span>
        <span className="block truncate text-muted-foreground">{details}</span>
      </span>
      <time>{time}</time>
    </>
  )
  if (!video.video_url)
    return (
      <Link className="result" to={href}>
        {body}
      </Link>
    )
  return (
    <Dialog
      onOpenChange={(open) => {
        if (open) {
          setState('loading')
          setSelected(result)
        }
      }}
    >
      <DialogTrigger
        className="result"
        aria-label={'Play ' + label + ' at ' + time + ' in ' + title}
      >
        {body}
      </DialogTrigger>
      <DialogContent className="max-w-3xl grid-cols-1 p-4 sm:p-5 max-h-[94dvh] overflow-auto">
        <DialogTitle className="truncate pr-9 leading-6">{title}</DialogTitle>
        <div className="relative overflow-hidden bg-black rounded-xl text-white">
          {state === 'failed' ? (
            <p className="text-center py-12">Preview unavailable.</p>
          ) : (
            <video
              className="w-full aspect-video max-h-[60dvh]"
              ref={player}
              controls
              playsInline
              muted
              autoPlay
              src={video.video_url}
              onLoadedMetadata={(e) => {
                e.currentTarget.currentTime = selected.timestamp_sec
              }}
              onCanPlay={() => setState('ready')}
              onWaiting={() => setState('loading')}
              onPlaying={() => setState('ready')}
              onError={() => setState('failed')}
            />
          )}
          {state === 'loading' && (
            <div className="absolute inset-0 grid place-content-center pointer-events-none">
              <Busy>Loading video…</Busy>
            </div>
          )}
        </div>
        {times.length > 1 && state !== 'failed' && (
          <div className="match-strip" role="group" aria-label="Matching moments in this video">
            {times.map((t) => {
              const active = t === selected.timestamp_sec
              return (
                <button
                  type="button"
                  key={t}

                  autoFocus={active}
                  aria-pressed={active}
                  onClick={() => seek(t)}
                >
                  {formatTimestampLabel(t)}
                </button>
              )
            })}
          </div>
        )}
        <div className="flex items-center justify-between gap-3">
          <DialogDescription aria-live="polite" className="truncate">
            <span className="moment-caption" key={selectedTime}>
              {selectedTime} ·{' '}
              {[selected.camera_name, selected.event_type?.replaceAll('_', ' ')]
                .filter(Boolean)
                .join(' · ')}
            </span>
          </DialogDescription>
          <Link
            className="flex items-center gap-1 text-sm text-violet-700 shrink-0"
            to={
              '/videos/' +
              video.video_id +
              '?t=' +
              selected.timestamp_sec +
              '&autoplay=1&chat=' +
              chatId
            }
          >
            Open full video <ArrowUpRight size={16} />
          </Link>
        </div>
      </DialogContent>
    </Dialog>
  )
}
