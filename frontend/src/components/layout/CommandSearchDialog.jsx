import React, { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileVideo, FolderSearch, History, Search } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useTracer } from '@/context/TracerContext'
import { formatTimestampLabel, getEventDisplaySummary } from '@/lib/utils'

export function CommandSearchDialog() {
  const navigate = useNavigate()
  const { searchOpen, setSearchOpen, investigations, videos, evidence, selectInvestigation } =
    useTracer()
  const [term, setTerm] = useState('')

  const matches = useMemo(() => {
    const q = term.trim().toLowerCase()
    const matchText = (val) => !q || (val || '').toLowerCase().includes(q)

    return {
      investigations: investigations
        .filter((inv) => matchText(inv.title) || inv.messages.some((m) => matchText(m.content)))
        .slice(0, 4),
      videos: videos
        .filter((v) => matchText(v.title) || matchText(v.filename) || matchText(v.camera_name))
        .slice(0, 4),
      evidence: evidence
        .filter(
          (e) =>
            matchText(getEventDisplaySummary(e)) ||
            matchText(e.camera_name) ||
            matchText(e.video_filename) ||
            matchText(e.zone_name) ||
            (e.detected_objects || []).some((o) => matchText(o))
        )
        .slice(0, 4),
    }
  }, [term, investigations, videos, evidence])

  const closeAndReset = () => {
    setSearchOpen(false)
    setTerm('')
  }

  return (
    <Dialog open={searchOpen} onOpenChange={(open) => (open ? setSearchOpen(true) : closeAndReset())}>
      <DialogContent className="max-w-xl gap-0 overflow-hidden p-0">
        <DialogHeader className="sr-only">
          <DialogTitle>Quick Search</DialogTitle>
        </DialogHeader>
        <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
          <Search className="h-4 w-4 text-lavender-500" />
          <Input
            value={term}
            onChange={(e) => setTerm(e.target.value)}
            placeholder="Search investigations, uploaded videos, or evidence..."
            autoFocus
            className="h-8 border-0 bg-transparent px-0 text-sm shadow-none focus-visible:ring-0"
          />
        </div>
        <div className="max-h-[60vh] space-y-4 overflow-y-auto p-4 thin-scroll">
          {matches.investigations.length > 0 && (
            <div>
              <p className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                Investigations
              </p>
              <div className="space-y-0.5">
                {matches.investigations.map((inv) => (
                  <button
                    key={inv.id}
                    type="button"
                    onClick={() => {
                      selectInvestigation(inv.id)
                      navigate('/')
                      closeAndReset()
                    }}
                    className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-sm hover:bg-lavender-50"
                  >
                    <History className="h-4 w-4 shrink-0 text-lavender-500" />
                    <span className="truncate font-medium text-foreground">{inv.title}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {matches.evidence.length > 0 && (
            <div>
              <p className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                Indexed Evidence
              </p>
              <div className="space-y-0.5">
                {matches.evidence.map((evt) => (
                  <button
                    key={evt.event_id}
                    type="button"
                    onClick={() => {
                      navigate(`/evidence/${evt.event_id}`)
                      closeAndReset()
                    }}
                    className="flex w-full items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-left text-sm hover:bg-lavender-50"
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <FolderSearch className="h-4 w-4 shrink-0 text-ice-400" />
                      <span className="truncate text-foreground">{getEventDisplaySummary(evt)}</span>
                    </span>
                    <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
                      {formatTimestampLabel(evt.timestamp_sec)}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {matches.videos.length > 0 && (
            <div>
              <p className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                Videos
              </p>
              <div className="space-y-0.5">
                {matches.videos.map((vid) => (
                  <button
                    key={vid.video_id}
                    type="button"
                    onClick={() => {
                      navigate(`/videos/${vid.video_id}`)
                      closeAndReset()
                    }}
                    className="flex w-full items-center justify-between gap-3 rounded-xl px-2.5 py-2 text-left text-sm hover:bg-lavender-50"
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <FileVideo className="h-4 w-4 shrink-0 text-muted-foreground" />
                      <span className="truncate font-medium text-foreground">{vid.filename}</span>
                    </span>
                    <span className="shrink-0 text-xs text-muted-foreground">{vid.status}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {matches.investigations.length === 0 &&
            matches.evidence.length === 0 &&
            matches.videos.length === 0 && (
              <p className="py-8 text-center text-sm text-muted-foreground">
                No matching items found for “{term}”.
              </p>
            )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
