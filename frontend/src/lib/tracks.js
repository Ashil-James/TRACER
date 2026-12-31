// Number the complete recording once, so seeking or hiding an object never renumbers it.
export function withDisplayNumbers(tracks) {
  const counts = new Map()
  return [...tracks]
    .sort((a, b) => a.first_seen_sec - b.first_seen_sec || a.local_track_id - b.local_track_id)
    .map((track) => {
      const name = track.class_name
      const display_number = (counts.get(name) || 0) + 1
      counts.set(name, display_number)
      return { ...track, display_number }
    })
}

export function trackSummary(counts) {
  const { person = 0, ...other } = counts
  const objects = Object.values(other).reduce((total, n) => total + n, 0)
  return `${person} ${person === 1 ? 'person' : 'people'} · ${objects} other ${objects === 1 ? 'object' : 'objects'}`
}

// Samples are ordered [seconds, left, top, right, bottom] in source pixels.
export function boxAt(samples, time) {
  if (!samples.length || time < samples[0][0] || time > samples.at(-1)[0] + 0.18) return null
  let low = 0
  let high = samples.length
  while (low < high) {
    const mid = Math.floor((low + high) / 2)
    if (samples[mid][0] <= time) low = mid + 1
    else high = mid
  }
  const prev = samples[low - 1]
  const next = samples[low]
  const elapsed = time - prev[0]
  // Interpolate between regular samples, hide the box during long occlusions.
  if (!next || next[0] - prev[0] > 0.6) return elapsed <= 0.18 ? prev.slice(1) : null
  const weight = elapsed / (next[0] - prev[0])
  return prev.slice(1).map((v, i) => v + (next[i + 1] - v) * weight)
}

export function labelPosition(box, labelWidth, labelHeight, videoWidth, videoHeight, placed) {
  const x = Math.max(0, Math.min((box[0] + box[2] - labelWidth) / 2, videoWidth - labelWidth))
  const overlaps = (y) => placed.some((r) =>
    x < r.x + r.width && x + labelWidth > r.x && Math.abs(y - r.y) < labelHeight
  )
  const step = labelHeight * 1.12
  // Use a higher row for adjacent heads, then try below if there is no headroom.
  let y = box[1] - labelHeight
  while (y >= 0 && overlaps(y)) y -= step
  if (y < 0) {
    y = Math.min(box[3], videoHeight - labelHeight)
    while (y + labelHeight <= videoHeight && overlaps(y)) y += step
    if (y + labelHeight > videoHeight) y = Math.max(0, box[1] - labelHeight)
  }
  return { x, y, width: labelWidth }
}
