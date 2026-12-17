import React from 'react'
import { useNavigate } from 'react-router-dom'
import { Camera, Clock3, ExternalLink, FileVideo, Play } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { EvidenceThumbnail } from '@/components/shared/EvidenceThumbnail'
import { EventTypeBadge } from '@/components/shared/StatusBadge'
import { useTracer } from '@/context/TracerContext'
import { cn, formatConfidence, formatTimestampLabel, getEventDisplaySummary } from '@/lib/utils'

export function EvidenceCard({ evidence, compact = false, className }) {
  const navigate = useNavigate()
  const { settings } = useTracer()
  const summaryText = getEventDisplaySummary(evidence)

  const confidenceLabel =
    settings.showConfidenceScores && typeof evidence.confidence === 'number'
      ? formatConfidence(evidence.confidence)
      : null

  const openDetails = (autoplay = false) => {
    navigate(autoplay ? `/evidence/${evidence.event_id}?autoplay=1` : `/evidence/${evidence.event_id}`)
  }

  return (
    <article
      className={cn(
        'group flex flex-col overflow-hidden rounded-2xl border border-[#EAE9F2] bg-white shadow-card transition-all duration-200 hover:border-lavender-200 hover:shadow-card-hover',
        className
      )}
    >
      <button
        type="button"
        onClick={() => openDetails(true)}
        className="block w-full text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label={`Play evidence clip from ${evidence.camera_name} at ${formatTimestampLabel(evidence.timestamp_sec)}`}
      >
        <EvidenceThumbnail
          src={evidence.thumbnail_url}
          alt={summaryText}
          cameraId={evidence.camera_id}
          timestampSec={evidence.timestamp_sec}
          showPlayOverlay
          compact={compact}
        />
      </button>

      <div className="flex flex-1 flex-col p-3.5">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-1.5">
          <EventTypeBadge eventType={evidence.event_type} />
          {confidenceLabel ? (
            <Badge variant="outline" className="border-lavender-200/80 bg-lavender-50/70 text-lavender-700 font-mono text-[10px]">
              {confidenceLabel} match
            </Badge>
          ) : (
            <span className="text-[10.5px] text-muted-foreground/80">Score N/A</span>
          )}
        </div>

        <p className="line-clamp-2 text-[13px] leading-relaxed text-[#222233]">
          {summaryText}
        </p>

        <div className="mt-3 space-y-1.5 rounded-xl bg-[#F8F8FB] p-2.5 text-[11.5px] text-[#525268]">
          <div className="flex items-center gap-1.5 min-w-0">
            <FileVideo className="h-3.5 w-3.5 shrink-0 text-lavender-500" />
            <span className="truncate font-medium text-[#303044]" title={evidence.video_filename}>
              {evidence.video_filename}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="flex min-w-0 items-center gap-1.5">
              <Camera className="h-3.5 w-3.5 shrink-0 text-[#7F7F99]" />
              <span className="truncate">{evidence.camera_name}</span>
            </span>
            <span className="flex shrink-0 items-center gap-1 font-mono text-[11px] font-medium text-lavender-700">
              <Clock3 className="h-3 w-3" />
              {formatTimestampLabel(evidence.timestamp_sec)}
            </span>
          </div>
        </div>

        {evidence.detected_objects?.length > 0 && (
          <div className="mt-2.5 flex flex-wrap gap-1">
            {evidence.detected_objects.slice(0, 4).map((obj) => (
              <span
                key={obj}
                className="rounded-md bg-[#F2F2F7] px-1.5 py-0.5 text-[10.5px] font-medium text-[#5A5A72]"
              >
                {obj}
              </span>
            ))}
          </div>
        )}

        <div className="mt-3.5 flex items-center gap-2 pt-0.5">
          <Button
            type="button"
            size="sm"
            onClick={() => openDetails(true)}
            className="flex-1 rounded-xl text-xs"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            Play Video
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => openDetails(false)}
            className="flex-1 rounded-xl text-xs"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            View Details
          </Button>
        </div>
      </div>
    </article>
  )
}
