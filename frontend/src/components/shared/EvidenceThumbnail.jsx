import React from 'react'
import { Film, Play } from 'lucide-react'
import { cn, formatTimestampLabel } from '@/lib/utils'

/**
 * Clean 16:9 CCTV preview thumbnail for pre-recorded video clips.
 * Deliberately excludes any "LIVE" indicators — archive footage only.
 */
export function EvidenceThumbnail({
  src,
  alt,
  cameraId,
  timestampSec,
  durationSec,
  showPlayOverlay = false,
  className,
  compact = false,
}) {
  return (
    <div
      className={cn(
        'group relative aspect-video w-full overflow-hidden bg-[#1D1D2B] select-none',
        className
      )}
    >
      {src ? (
        <>
          <img
            src={src}
            alt={alt || 'Recorded CCTV frame'}
            loading="lazy"
            className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
          />
          <div className="cctv-scanlines pointer-events-none absolute inset-0" />
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/55 via-transparent to-black/25" />
        </>
      ) : (
        <div className="flex h-full w-full flex-col items-center justify-center gap-1.5 bg-gradient-to-br from-[#F2F1F8] to-[#E8E6F4] text-[#7D7A96]">
          <Film className={cn(compact ? 'h-5 w-5' : 'h-7 w-7', 'opacity-70')} />
          <span className="text-[11px] font-medium tracking-tight">Preview unavailable</span>
        </div>
      )}

      {cameraId && src && (
        <div className="absolute left-2 top-2 inline-flex items-center gap-1 rounded-md bg-black/55 px-1.5 py-0.5 font-mono text-[10px] font-medium text-white/95 backdrop-blur-sm">
          <span className="h-1.5 w-1.5 rounded-full bg-lavender-300" />
          {cameraId}
        </div>
      )}

      {timestampSec != null && (
        <div className="absolute bottom-2 right-2 rounded-md bg-black/65 px-1.5 py-0.5 font-mono text-[10px] font-medium text-white backdrop-blur-sm">
          {formatTimestampLabel(timestampSec)}
        </div>
      )}

      {timestampSec == null && durationSec != null && (
        <div className="absolute bottom-2 right-2 rounded-md bg-black/65 px-1.5 py-0.5 font-mono text-[10px] font-medium text-white backdrop-blur-sm">
          {formatTimestampLabel(durationSec)}
        </div>
      )}

      {showPlayOverlay && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/0 transition-colors duration-200 group-hover:bg-black/20">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white/90 text-[#171723] opacity-0 shadow-md backdrop-blur-sm transition-all duration-200 group-hover:scale-105 group-hover:opacity-100">
            <Play className="ml-0.5 h-4 w-4 fill-current" />
          </div>
        </div>
      )}
    </div>
  )
}
