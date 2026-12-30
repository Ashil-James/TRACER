export function sourceFor(result, videos) {
  return videos.find(
    (v) =>
      v.video_id === result.video_id &&
      v.status === 'Completed' &&
      (!result.session_id || !v.session_id || result.session_id === v.session_id),
  )
}

export function groupMoments(results, videos) {
  const groups = new Map()
  for (const r of results) {
    const source = sourceFor(r, videos)
    const key = JSON.stringify([
      r.video_id,
      r.session_id,
      r.primary_class,
      r.event_type,
      r.zone_name,
    ])
    if (!groups.has(key)) groups.set(key, { key, source, result: r, times: new Set() })
    const t = r.timestamp_sec
    if (Number.isFinite(t) && t >= 0) groups.get(key).times.add(t)
  }
  return Array.from(groups.values(), (group) => ({
    ...group,
    times: Array.from(group.times).sort((a, b) => a - b),
  }))
}

// Assign the exact offset, including fractions, only once metadata is available.
export function playMoment(player, seconds) {
  if (!Number.isFinite(seconds) || seconds < 0 || seconds >= player.duration) return false
  player.currentTime = seconds
  player.play().catch(() => {
    /* Browser playback policies may require pressing Play. */
  })
  return true
}
