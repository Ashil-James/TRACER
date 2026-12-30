import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Play, X } from 'lucide-react'
import { Busy } from '@/components/layout/AppShell'
import { formatTimestampLabel } from '@/lib/utils'
import { groupMoments, playMoment } from '@/lib/moments'

export function Moments({ results, videos, showTitle, selection, onJump }) {
  if (!results?.length) return null
  const groups = groupMoments(results, videos)
  return (
    <div className="moments">
      {groups.map(({ source, result: r, key, times }) => {
        if (!source || !source.video_url || !times.length)
          return (
            <p key={key} className="text-sm text-muted-foreground">
              This moment is unavailable.
            </p>
          )
        const title = source.title || source.filename
        const label = [r.primary_class, r.event_type?.replaceAll('_', ' ')]
          .filter(Boolean)
          .join(' · ')
        const detail = [showTitle && title, r.camera_name, r.zone_name?.replaceAll('_', ' ')]
          .filter(Boolean)
          .join(' · ')
        return (
          <div className="moment-group" key={key}>
            <div className="moment-label">
              {r.thumbnail_url && (
                <img
                  loading="lazy"
                  alt=""
                  src={r.thumbnail_url}
                  onError={(e) => (e.currentTarget.hidden = true)}
                />
              )}
              <div className="min-w-0">
                <p className="capitalize font-medium">{label}</p>
                <p className="text-muted-foreground truncate text-[13px]" title={detail}>
                  {detail}
                </p>
              </div>
            </div>
            <div className="moment-times">
              {times.map((seconds) => {
                const selected = selection?.result === r && selection.seconds === seconds
                const duplicate = times.some(
                  (t) => t !== seconds && Math.floor(t) === Math.floor(seconds),
                )
                const time =
                  formatTimestampLabel(seconds) +
                  (duplicate ? (seconds % 1).toFixed(3).slice(1) : '')
                return (
                  <button
                    key={seconds}
                    type="button"
                    aria-pressed={selected}
                    aria-label={'Play ' + label + ' at ' + time + ' in ' + title}
                    onClick={(e) => onJump(r, seconds, e.currentTarget)}
                  >
                    <Play size={11} fill="currentColor" />
                    {time}
                  </button>
                )
              })}
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function ChatPlayer({ selection, video, onClose }) {
  const ref = useRef(null)
  const [state, setState] = useState('loading')
  const { seconds, chatId } = selection
  const title = video.title || video.filename
  const href = '/videos/' + video.video_id + '?t=' + seconds + '&autoplay=1&chat=' + chatId
  useEffect(() => {
    const player = ref.current
    function jump() {
      if (!playMoment(player, seconds)) {
        player.pause()
        setState('outside')
      }
    }
    if (player.readyState >= 1) jump()
    else player.addEventListener('loadedmetadata', jump, { once: true })
    return () => player.removeEventListener('loadedmetadata', jump)
  }, [selection, seconds])
  return (
    <aside className="chat-player" aria-label="Video preview">
      <div className="player-heading">
        <span className="truncate font-medium" title={title}>
          {title}
        </span>
        <button
          className="tabular-nums text-violet-700 hover:underline"
          title="Replay from here"
          onClick={() => playMoment(ref.current, seconds)}
        >
          {formatTimestampLabel(seconds)}
        </button>
        <Link to={href} className="icon" title="Open full video" aria-label="Open full video">
          <ArrowUpRight size={17} />
        </Link>
        <button className="icon" onClick={onClose} aria-label="Close video" title="Close video">
          <X size={17} />
        </button>
      </div>
      <div className="chat-screen">
        <video
          ref={ref}
          src={video.video_url}
          controls
          muted
          playsInline
          preload="auto"
          aria-label={title}
          onError={() => setState('failed')}
          onWaiting={() => setState('loading')}
          onPlaying={() => setState('ready')}
          onCanPlay={() => setState('ready')}
          onSeeked={() => setState('ready')}
        />
        {state !== 'ready' && (
          <div className="absolute inset-0 grid place-items-center text-white text-sm pointer-events-none">
            {state === 'loading' ? (
              <Busy>Loading video…</Busy>
            ) : state === 'outside' ? (
              'Timestamp outside this video.'
            ) : (
              'Preview unavailable.'
            )}
          </div>
        )}
      </div>
    </aside>
  )
}
