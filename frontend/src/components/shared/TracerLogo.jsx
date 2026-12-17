import React from 'react'
import { cn } from '@/lib/utils'

/**
 * Custom T.R.A.C.E.R. brand icon (temporal frame lens + subtle crosshair).
 * Uses soft lavender gradient matching the clean light theme.
 */
export function TracerMark({ className, size = 'md' }) {
  const sizeClass =
    size === 'sm'
      ? 'h-6 w-6 rounded-lg'
      : size === 'lg'
        ? 'h-9 w-9 rounded-xl'
        : 'h-7 w-7 rounded-lg'

  return (
    <div
      className={cn(
        'relative flex shrink-0 items-center justify-center bg-gradient-to-br from-[#C8B9FA] via-[#9E87EE] to-[#7B62DD] shadow-[0_2px_8px_rgba(125,100,228,0.28)]',
        sizeClass,
        className
      )}
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        className={cn(size === 'sm' ? 'h-3.5 w-3.5' : size === 'lg' ? 'h-5 w-5' : 'h-4 w-4')}
        aria-hidden="true"
      >
        <circle cx="11" cy="11" r="5.5" stroke="white" strokeWidth="1.9" />
        <path d="M15.2 15.2L19 19" stroke="white" strokeWidth="1.9" strokeLinecap="round" />
        <circle cx="11" cy="11" r="1.8" fill="white" />
      </svg>
    </div>
  )
}

export function TracerLogo({ collapsed = false, className }) {
  return (
    <div className={cn('flex items-center gap-2.5 select-none', className)}>
      <TracerMark size="md" />
      {!collapsed && (
        <div className="flex flex-col leading-none">
          <span className="text-[15px] font-semibold tracking-[0.04em] text-[#171723]">
            T.R.A.C.E.R.
          </span>
          <span className="mt-0.5 text-[10px] font-medium tracking-[0.02em] text-muted-foreground">
            CCTV Archive AI
          </span>
        </div>
      )}
    </div>
  )
}
