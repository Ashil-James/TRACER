import React, { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowUp,
  Paperclip,
  Repeat,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Button } from '@/components/ui/button'
import { SUGGESTED_PROMPTS } from '@/data/mockData'
import { cn } from '@/lib/utils'

const EVENT_FILTERS = [
  { value: 'all', label: 'All events' },
  { value: 'entry', label: 'Entry' },
  { value: 'exit', label: 'Exit' },
  { value: 'loitering', label: 'Loitering' },
  { value: 'restricted_access', label: 'Restricted access' },
  { value: 'general_activity', label: 'General activity' },
]

export function ChatComposer({
  value,
  onChange,
  onSubmit,
  disabled = false,
  compact = false,
  crossCameraMode = false,
  onToggleCrossCamera,
  eventType = 'all',
  onEventTypeChange,
  cameraScopeLabel,
}) {
  const navigate = useNavigate()
  const textareaRef = useRef(null)
  const [focused, setFocused] = useState(false)
  const [promptsOpen, setPromptsOpen] = useState(false)
  const [filterOpen, setFilterOpen] = useState(false)

  const canSend = value.trim().length > 0 && !disabled

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      if (canSend) onSubmit(value)
    }
  }

  const handleSelectPrompt = (promptQuery) => {
    setPromptsOpen(false)
    onChange(promptQuery)
    onSubmit(promptQuery)
  }

  return (
    <div
      className={cn(
        'w-full overflow-hidden rounded-[22px] border bg-white transition-all duration-200',
        focused
          ? 'border-lavender-300 shadow-composer-focus'
          : 'border-[#E7E6F0] shadow-composer'
      )}
    >
      <div className={cn('px-4 pt-3.5 pb-2.5', compact && 'px-3.5 pt-3 pb-2')}>
        <textarea
          ref={textareaRef}
          rows={compact ? 2 : 3}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          placeholder={
            compact
              ? 'Ask a follow-up question about uploaded recordings...'
              : 'Ask anything about your uploaded CCTV recordings...'
          }
          className={cn(
            'w-full resize-none border-0 bg-transparent text-[14px] leading-relaxed text-[#1B1B2A] placeholder:text-[#9898AD] focus:outline-none disabled:opacity-60',
            compact ? 'min-h-[44px] max-h-[120px]' : 'min-h-[68px] max-h-[160px]'
          )}
        />

        {/* Inner control row matching the screenshot */}
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={onToggleCrossCamera}
              className={cn(
                'inline-flex h-8 items-center gap-1.5 rounded-xl border px-3 text-[12px] font-medium transition-all',
                crossCameraMode
                  ? 'border-lavender-300 bg-lavender-50 text-lavender-700 shadow-xs'
                  : 'border-[#E6E5F0] bg-[#FAFAFD] text-[#5B5B72] hover:border-lavender-200 hover:bg-lavender-50/60 hover:text-lavender-700'
              )}
              title="Search for matching appearances across recordings"
            >
              <Repeat className="h-3.5 w-3.5" />
              <span>Cross-Camera Match</span>
            </button>

            <Popover open={filterOpen} onOpenChange={setFilterOpen}>
              <PopoverTrigger asChild>
                <button
                  type="button"
                  className={cn(
                    'inline-flex h-8 items-center gap-1.5 rounded-xl border px-2.5 text-[12px] font-medium transition-colors',
                    eventType !== 'all'
                      ? 'border-ice-200 bg-ice-50 text-[#3B62B8]'
                      : 'border-[#E6E5F0] bg-white text-[#6A6A82] hover:border-lavender-200 hover:text-foreground'
                  )}
                  title="Filter by event type"
                  aria-label="Filter by event type"
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                  {eventType !== 'all' && (
                    <span className="hidden sm:inline capitalize">{eventType.replace('_', ' ')}</span>
                  )}
                </button>
              </PopoverTrigger>
              <PopoverContent align="start" className="w-60 p-3">
                <p className="mb-2 text-xs font-semibold text-foreground">Filter event type</p>
                <div className="space-y-1">
                  {EVENT_FILTERS.map((f) => (
                    <button
                      key={f.value}
                      type="button"
                      onClick={() => {
                        onEventTypeChange?.(f.value)
                        setFilterOpen(false)
                      }}
                      className={cn(
                        'flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors',
                        eventType === f.value
                          ? 'bg-lavender-50 font-medium text-lavender-700'
                          : 'text-[#4A4A60] hover:bg-[#F4F3FA]'
                      )}
                    >
                      <span>{f.label}</span>
                      {eventType === f.value && (
                        <span className="h-1.5 w-1.5 rounded-full bg-lavender-500" />
                      )}
                    </button>
                  ))}
                </div>
                {cameraScopeLabel && (
                  <p className="mt-2.5 border-t border-border pt-2 text-[11px] text-muted-foreground">
                    Scope: <span className="font-medium text-foreground">{cameraScopeLabel}</span>
                  </p>
                )}
              </PopoverContent>
            </Popover>

            {eventType !== 'all' && (
              <button
                type="button"
                onClick={() => onEventTypeChange?.('all')}
                className="inline-flex h-7 items-center gap-1 rounded-full bg-ice-50 px-2 text-[11px] font-medium text-[#3B62B8] hover:bg-ice-100"
              >
                <span className="capitalize">{eventType.replace('_', ' ')}</span>
                <X className="h-3 w-3" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            {value && (
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                onClick={() => onChange('')}
                className="text-muted-foreground hover:text-foreground"
                aria-label="Clear query"
              >
                <X className="h-3.5 w-3.5" />
              </Button>
            )}

            <button
              type="button"
              onClick={() => canSend && onSubmit(value)}
              disabled={!canSend}
              aria-label="Send investigation query"
              className="tracer-send-orb flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-white transition-all duration-150 active:scale-95 disabled:cursor-not-allowed disabled:text-[#A4A1B8]"
            >
              <ArrowUp className="h-4 w-4 stroke-[2.2]" />
            </button>
          </div>
        </div>
      </div>

      {/* Subtle footer bar matching reference screenshot */}
      <div className="flex items-center justify-between border-t border-[#F0EFF6] bg-[#FAFAFD] px-4 py-2">
        <Popover open={promptsOpen} onOpenChange={setPromptsOpen}>
          <PopoverTrigger asChild>
            <button
              type="button"
              className="inline-flex items-center gap-1.5 rounded-lg px-1.5 py-1 text-[12px] font-medium text-[#5A5670] transition-colors hover:bg-lavender-50 hover:text-lavender-700"
            >
              <Sparkles className="h-3.5 w-3.5 text-lavender-500" />
              <span>Suggested prompts</span>
            </button>
          </PopoverTrigger>
          <PopoverContent align="start" side="top" className="w-80 p-2">
            <p className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              Investigation Queries
            </p>
            <div className="space-y-0.5">
              {SUGGESTED_PROMPTS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleSelectPrompt(item.query)}
                  className="flex w-full flex-col rounded-xl px-2.5 py-2 text-left transition-colors hover:bg-lavender-50"
                >
                  <span className="text-[12.5px] font-medium text-[#1D1D2D]">{item.title}</span>
                  <span className="mt-0.5 text-[11.5px] text-muted-foreground">{item.query}</span>
                </button>
              ))}
            </div>
          </PopoverContent>
        </Popover>

        <button
          type="button"
          onClick={() => navigate('/upload')}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E6E5F0] bg-white px-2.5 py-1 text-[12px] font-medium text-[#47475E] shadow-[0_1px_2px_rgba(17,17,24,0.02)] transition-colors hover:border-lavender-200 hover:bg-lavender-50 hover:text-lavender-700"
        >
          <Paperclip className="h-3.5 w-3.5 text-[#7A7A95]" />
          <span>Upload video</span>
        </button>
      </div>
    </div>
  )
}
