import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs) {
  return twMerge(clsx(inputs))
}

export function formatConfidence(value) {
  if (typeof value !== 'number' || Number.isNaN(value)) return ''
  const pct = value <= 1 ? Math.round(value * 100) : Math.round(value)
  return `${Math.max(0, Math.min(100, pct))}%`
}

export function formatTimestampLabel(seconds) {
  if (typeof seconds !== 'number' || Number.isNaN(seconds) || seconds < 0) return '00:00'
  const total = Math.floor(seconds)
  const hrs = Math.floor(total / 3600)
  const mins = Math.floor((total % 3600) / 60)
  const secs = total % 60
  const pad = (n) => String(n).padStart(2, '0')
  if (hrs > 0) return `${pad(hrs)}:${pad(mins)}:${pad(secs)}`
  return `${pad(mins)}:${pad(secs)}`
}

export function formatDuration(seconds) {
  if (typeof seconds !== 'number' || Number.isNaN(seconds) || seconds < 0) return '—'
  return formatTimestampLabel(seconds)
}

export function formatFileSize(bytes) {
  if (typeof bytes !== 'number' || Number.isNaN(bytes) || bytes < 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let val = bytes / 1024
  let unitIdx = 0
  while (val >= 1024 && unitIdx < units.length - 1) {
    val /= 1024
    unitIdx += 1
  }
  return `${val >= 100 ? val.toFixed(0) : val.toFixed(1)} ${units[unitIdx]}`
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatShortDate(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatTimeOnly(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function getRelativeGroup(iso) {
  if (!iso) return 'Older'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return 'Older'

  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const startOfDate = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  const diffDays = Math.floor((startOfToday - startOfDate) / (24 * 60 * 60 * 1000))

  if (diffDays <= 0) return 'Today'
  if (diffDays === 1) return 'Yesterday'
  if (diffDays <= 7) return '7 days'
  return 'Older'
}

export function getEventDisplaySummary(event) {
  if (!event) return ''
  if (event.vlm_caption && String(event.vlm_caption).trim()) {
    return event.vlm_caption
  }
  const typeLabel = String(event.event_type || 'activity').replace(/_/g, ' ')
  const zoneLabel = event.zone_name || 'general'
  const objects = Array.isArray(event.detected_objects) ? event.detected_objects : []
  const objText = objects.length > 0 ? objects.join(', ') : 'tracked object'
  const trackPart = event.display_number != null ? ` (${event.primary_class} #${event.display_number})` : ''
  return `${typeLabel.charAt(0).toUpperCase() + typeLabel.slice(1)} in ${zoneLabel} — ${objText}${trackPart}`
}
