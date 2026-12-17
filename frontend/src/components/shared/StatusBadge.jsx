import React from 'react'
import { CheckCircle2, Clock3, Loader2, XCircle } from 'lucide-react'
import { Badge } from '@/components/ui/badge'

const VIDEO_STATUS_META = {
  Completed: {
    variant: 'success',
    icon: CheckCircle2,
    label: 'Completed',
  },
  Processing: {
    variant: 'secondary',
    icon: Loader2,
    label: 'Processing',
    spin: true,
  },
  Queued: {
    variant: 'info',
    icon: Clock3,
    label: 'Queued',
  },
  Uploaded: {
    variant: 'info',
    icon: Clock3,
    label: 'Uploaded',
  },
  Failed: {
    variant: 'destructive',
    icon: XCircle,
    label: 'Failed',
  },
}

export function VideoStatusBadge({ status }) {
  const normalized = status
    ? status.charAt(0).toUpperCase() + status.slice(1).toLowerCase()
    : 'Uploaded'
  const meta = VIDEO_STATUS_META[normalized] || VIDEO_STATUS_META.Uploaded
  const Icon = meta.icon
  return (
    <Badge variant={meta.variant} className="font-medium">
      <Icon className={`h-3 w-3 ${meta.spin ? 'animate-spin' : ''}`} />
      {meta.label}
    </Badge>
  )
}

const EVENT_TYPE_LABELS = {
  entry: { label: 'Entry', variant: 'blue' },
  exit: { label: 'Exit', variant: 'muted' },
  loitering: { label: 'Loitering', variant: 'warning' },
  restricted_access: { label: 'Restricted Access', variant: 'destructive' },
  general_activity: { label: 'Activity', variant: 'secondary' },
}

export function EventTypeBadge({ eventType }) {
  const meta = EVENT_TYPE_LABELS[eventType] || { label: eventType || 'Event', variant: 'outline' }
  return <Badge variant={meta.variant}>{meta.label}</Badge>
}
