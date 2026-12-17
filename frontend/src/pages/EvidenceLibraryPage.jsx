import React, { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FolderSearch, MessageSquareText, Search } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { EvidenceCard } from '@/components/chat/EvidenceCard'
import { EmptyState } from '@/components/shared/EmptyState'
import { useTracer } from '@/context/TracerContext'
import { cn, getEventDisplaySummary } from '@/lib/utils'

const EVENT_TYPE_OPTIONS = [
  { value: 'all', label: 'All event types' },
  { value: 'entry', label: 'Entry' },
  { value: 'exit', label: 'Exit' },
  { value: 'loitering', label: 'Loitering' },
  { value: 'restricted_access', label: 'Restricted access' },
  { value: 'general_activity', label: 'General activity' },
]

export function EvidenceLibraryPage() {
  const navigate = useNavigate()
  const { evidence, cameras, startNewInvestigation } = useTracer()

  const [query, setQuery] = useState('')
  const [cameraFilter, setCameraFilter] = useState('all')
  const [eventTypeFilter, setEventTypeFilter] = useState('all')
  const [objectFilter, setObjectFilter] = useState('all')

  const availableObjects = useMemo(() => {
    const set = new Set()
    evidence.forEach((evt) => (evt.detected_objects || []).forEach((obj) => set.add(obj)))
    return Array.from(set).sort()
  }, [evidence])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return evidence.filter((evt) => {
      if (cameraFilter !== 'all' && evt.camera_id !== cameraFilter) return false
      if (eventTypeFilter !== 'all' && evt.event_type !== eventTypeFilter) return false
      if (objectFilter !== 'all' && !(evt.detected_objects || []).includes(objectFilter)) {
        return false
      }
      if (!q) return true
      return (
        getEventDisplaySummary(evt).toLowerCase().includes(q) ||
        (evt.vlm_caption || '').toLowerCase().includes(q) ||
        (evt.video_filename || '').toLowerCase().includes(q) ||
        (evt.camera_id || '').toLowerCase().includes(q) ||
        (evt.camera_name || '').toLowerCase().includes(q) ||
        (evt.zone_name || '').toLowerCase().includes(q) ||
        (evt.detected_objects || []).some((o) => String(o).toLowerCase().includes(q))
      )
    })
  }, [evidence, query, cameraFilter, eventTypeFilter, objectFilter])

  const clearFilters = () => {
    setQuery('')
    setCameraFilter('all')
    setEventTypeFilter('all')
    setObjectFilter('all')
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto bg-white thin-scroll">
      <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-8 sm:py-8">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-[#F1F0F6] pb-5">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-lavender-600">
              Retrieved Evidence
            </p>
            <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] text-[#151522]">
              Evidence Library
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Browse indexed CCTV events with timestamps, camera IDs, and detected objects. Scores
              appear only when supplied by the backend.
            </p>
          </div>
          <Button
            size="sm"
            onClick={() => {
              startNewInvestigation()
              navigate('/')
            }}
          >
            <MessageSquareText className="h-4 w-4" />
            Ask AI Chat
          </Button>
        </div>

        {/* Search & Filters */}
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search descriptions, objects, filenames, camera ID..."
              className="pl-9"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Select value={cameraFilter} onValueChange={setCameraFilter}>
              <SelectTrigger className="h-10 w-[180px]">
                <SelectValue placeholder="All cameras" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All cameras</SelectItem>
                {cameras.map((cam) => (
                  <SelectItem key={cam.camera_id} value={cam.camera_id}>
                    {cam.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select value={eventTypeFilter} onValueChange={setEventTypeFilter}>
              <SelectTrigger className="h-10 w-[170px]">
                <SelectValue placeholder="All event types" />
              </SelectTrigger>
              <SelectContent>
                {EVENT_TYPE_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        {/* Detected Object Filter Chips */}
        {availableObjects.length > 0 && (
          <div className="mb-6 flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11.5px] font-medium text-muted-foreground">Objects:</span>
            <button
              type="button"
              onClick={() => setObjectFilter('all')}
              className={cn(
                'rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors',
                objectFilter === 'all'
                  ? 'border-lavender-300 bg-lavender-50 text-lavender-700'
                  : 'border-[#EAE9F2] bg-white text-[#57576E] hover:bg-[#F7F6FC]'
              )}
            >
              All
            </button>
            {availableObjects.map((obj) => (
              <button
                key={obj}
                type="button"
                onClick={() => setObjectFilter(obj)}
                className={cn(
                  'rounded-full border px-2.5 py-1 text-[11px] font-medium capitalize transition-colors',
                  objectFilter === obj
                    ? 'border-lavender-300 bg-lavender-50 text-lavender-700'
                    : 'border-[#EAE9F2] bg-white text-[#57576E] hover:bg-[#F7F6FC]'
                )}
              >
                {obj}
              </button>
            ))}
          </div>
        )}

        {filtered.length === 0 ? (
          <EmptyState
            icon={FolderSearch}
            title="No evidence matches your filters"
            description="Try clearing a filter or broadening your search term to view indexed CCTV events."
            action={
              <Button variant="outline" size="sm" onClick={clearFilters}>
                Clear filters
              </Button>
            }
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((evt) => (
              <EvidenceCard key={evt.event_id} evidence={evt} />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
