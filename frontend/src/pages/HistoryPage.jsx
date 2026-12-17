import React, { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import {
  ArrowRight,
  Clock3,
  History,
  MessageSquareText,
  Pencil,
  Plus,
  Search,
  Trash2,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { EmptyState } from '@/components/shared/EmptyState'
import { useTracer } from '@/context/TracerContext'
import { formatDateTime } from '@/lib/utils'

export function HistoryPage() {
  const navigate = useNavigate()
  const {
    investigations,
    selectInvestigation,
    startNewInvestigation,
    renameInvestigationById,
    deleteInvestigationById,
  } = useTracer()

  const [query, setQuery] = useState('')
  const [renaming, setRenaming] = useState(null)
  const [renameValue, setRenameValue] = useState('')
  const [deleting, setDeleting] = useState(null)

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return investigations
    return investigations.filter(
      (inv) =>
        inv.title.toLowerCase().includes(q) ||
        inv.messages.some((m) => (m.content || '').toLowerCase().includes(q))
    )
  }, [investigations, query])

  const openRename = (inv) => {
    setRenaming(inv)
    setRenameValue(inv.title)
  }

  const handleRenameSubmit = async (e) => {
    e.preventDefault()
    if (!renaming || !renameValue.trim()) return
    await renameInvestigationById(renaming.id, renameValue)
    toast.success('Investigation renamed.')
    setRenaming(null)
  }

  const handleConfirmDelete = async () => {
    if (!deleting) return
    await deleteInvestigationById(deleting.id)
    toast.success('Investigation deleted.')
    setDeleting(null)
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto bg-white thin-scroll">
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-8 sm:py-8">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-[#F1F0F6] pb-5">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-lavender-600">
              Past Sessions
            </p>
            <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] text-[#151522]">
              Investigation History
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Reopen, continue, rename, or remove previous natural-language CCTV investigations.
            </p>
          </div>
          <Button
            size="sm"
            onClick={() => {
              startNewInvestigation()
              navigate('/')
            }}
          >
            <Plus className="h-4 w-4" />
            New Investigation
          </Button>
        </div>

        <div className="relative mb-6 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search titles or queries..."
            className="pl-9"
          />
        </div>

        {filtered.length === 0 ? (
          <EmptyState
            icon={History}
            title="No investigations found"
            description="Start a new investigation in the AI chat to search uploaded CCTV recordings and save threads here."
            action={
              <Button
                onClick={() => {
                  startNewInvestigation()
                  navigate('/')
                }}
              >
                Start Investigation
              </Button>
            }
          />
        ) : (
          <div className="space-y-3">
            {filtered.map((inv) => {
              const firstUserQuery = inv.messages.find((m) => m.role === 'user')?.content || ''
              const evidenceCount = inv.messages.reduce(
                (acc, m) => acc + (m.evidence_ids?.length || 0),
                0
              )
              return (
                <article
                  key={inv.id}
                  className="group flex flex-col gap-3 rounded-2xl border border-[#EAE9F2] bg-white p-4 shadow-card transition-all hover:border-lavender-200 hover:shadow-card-hover sm:flex-row sm:items-center sm:justify-between"
                >
                  <button
                    type="button"
                    onClick={() => {
                      selectInvestigation(inv.id)
                      navigate('/')
                    }}
                    className="flex min-w-0 flex-1 items-start gap-3.5 text-left focus:outline-none"
                  >
                    <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-lavender-50 text-lavender-600 transition-colors group-hover:bg-lavender-100">
                      <MessageSquareText className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="truncate text-[14.5px] font-semibold text-[#181827]">
                          {inv.title}
                        </h2>
                        <Badge variant="muted" className="text-[10.5px]">
                          {evidenceCount} evidence {evidenceCount === 1 ? 'clip' : 'clips'}
                        </Badge>
                      </div>
                      {firstUserQuery && (
                        <p className="mt-1 truncate text-[13px] text-[#5C5C74]">
                          “{firstUserQuery}”
                        </p>
                      )}
                      <p className="mt-1.5 flex items-center gap-1.5 text-[11.5px] text-muted-foreground">
                        <Clock3 className="h-3 w-3" />
                        <span>{formatDateTime(inv.updated_at || inv.created_at)}</span>
                        <span>·</span>
                        <span>{inv.messages.length} messages</span>
                      </p>
                    </div>
                  </button>

                  <div className="flex shrink-0 items-center gap-1.5 sm:pl-3">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        selectInvestigation(inv.id)
                        navigate('/')
                      }}
                      className="rounded-xl text-xs"
                    >
                      Continue
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      onClick={() => openRename(inv)}
                      aria-label={`Rename ${inv.title}`}
                      className="text-muted-foreground hover:text-foreground"
                    >
                      <Pencil className="h-4 w-4" />
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      onClick={() => setDeleting(inv)}
                      aria-label={`Delete ${inv.title}`}
                      className="text-muted-foreground hover:bg-rose-50 hover:text-destructive"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </div>

      {/* Rename Dialog */}
      <Dialog open={Boolean(renaming)} onOpenChange={(open) => !open && setRenaming(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename investigation</DialogTitle>
            <DialogDescription>
              Give this conversation thread a clear case title for easy retrieval.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleRenameSubmit} className="space-y-4">
            <Input
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              placeholder="Investigation title"
              autoFocus
            />
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setRenaming(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!renameValue.trim()}>
                Save title
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Delete Confirmation Dialog */}
      <Dialog open={Boolean(deleting)} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete investigation?</DialogTitle>
            <DialogDescription>
              This will permanently remove{' '}
              <span className="font-medium text-foreground">{deleting?.title}</span> from your
              investigation history.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="destructive" onClick={handleConfirmDelete}>
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
