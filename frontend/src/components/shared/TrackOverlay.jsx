import React, { useEffect, useState } from 'react'
import { getVideoTracks } from '@/services/videosService'
import { boxAt, labelPosition, withDisplayNumbers } from '@/lib/tracks'

const COLORS = ['#5eead4', '#fde047', '#93c5fd', '#f9a8d4', '#c4b5fd']

export function TrackOverlay({ videoRef, video, visible }) {
  const [tracks, setTracks] = useState([])
  const [time, setTime] = useState(0)
  const [failed, setFailed] = useState(false)
  const { video_id, session_id, width, height } = video

  useEffect(() => {
    const controller = new AbortController()
    setFailed(false)
    setTracks([])
    getVideoTracks(video_id, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setTracks(withDisplayNumbers(data)) })
      .catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [video_id, session_id])

  useEffect(() => {
    const player = videoRef.current
    if (!visible || !player) return
    let frame
    const update = () => {
      cancelAnimationFrame(frame)
      setTime(player.currentTime)
      if (!player.paused && !player.ended) frame = requestAnimationFrame(update)
    }
    update()
    player.addEventListener('play', update)
    player.addEventListener('seeked', update)
    return () => {
      cancelAnimationFrame(frame)
      player.removeEventListener('play', update)
      player.removeEventListener('seeked', update)
    }
  }, [videoRef, visible, video_id])

  if (!visible) return null
  if (failed) return <span className="absolute bottom-3 left-3 rounded bg-black/70 px-2 py-1 text-xs text-white">Tracking overlay unavailable</span>
  const size = Math.max(width / 55, height / 32)
  const labels = []
  const boxes = []
  const placed = []
  for (const { local_track_id: id, display_number, class_name: name, samples } of tracks) {
    const box = boxAt(samples, time)
    if (!box) continue
    const [left, top, right, bottom] = box
    const color = COLORS[(id - 1) % COLORS.length]
    const label = `${name} #${display_number}`
    const h = 1.35 * size
    const pos = labelPosition(box, (label.length * 0.62 + 0.7) * size, h, width, height, placed)
    placed.push(pos)
    const cx = (left + right) / 2
    const above = pos.y < top
    boxes.push(
      <g key={id} fill="none" stroke={color} strokeWidth={size * 0.12}>
        <rect x={left} y={top} width={right - left} height={bottom - top} />
        <line x1={cx} x2={cx} y1={above ? top : bottom} y2={above ? pos.y + h : pos.y} />
      </g>
    )
    labels.push(
      <g key={id}>
        <rect x={pos.x} y={pos.y} width={pos.width} height={h} fill={color} />
        <text x={pos.x + size * 0.35} y={pos.y + size} fontSize={size} fontWeight="bold" fontFamily="monospace" fill="#121225">
          {label}
        </text>
      </g>
    )
  }
  return (
    <svg
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 h-full w-full"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="xMidYMid meet"
    >
      {boxes}
      {labels}
    </svg>
  )
}
