import React, { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import {
  ArrowUpDown,
  Calendar,
  Camera,
  Eye,
  FileVideo,
  Grid,
  List,
  Search,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Progress } from '@/components/ui/progress'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { EvidenceThumbnail } from '@/components/shared/EvidenceThumbnail'
import { trackSummary } from '@/lib/tracks'
import { VideoStatusBadge } from '@/components/shared/StatusBadge'
import { EmptyState } from '@/components/shared/EmptyState'
import { useTracer } from '@/context/TracerContext'
import { cn, formatDuration, formatFileSize, formatShortDate } from '@/lib/utils'

export function VideoLibraryPage() {
  const navigate = useNavigate()
  const { videos, cameras, deleteVideoById, settings } = useTracer()

  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [cameraFilter, setCameraFilter] = useState('all')
  const [sortBy, setSortBy] = useState('uploaded_desc')
  const [viewMode, setViewMode] = useState('grid')
  const [pendingDelete, setPendingDelete] = useState(null)

  const filteredVideos = useMemo(() => {
    const q = query.trim().toLowerCase()
    const list = videos.filter((v) => {
      if (statusFilter !== 'all' && v.status !== statusFilter) return false
      if (cameraFilter !== 'all' && v.camera_id !== cameraFilter) return false
      if (!q) return true
      return (
        v.filename.toLowerCase().includes(q) ||
        (v.title || '').toLowerCase().includes(q) ||
        (v.camera_name || '').toLowerCase().includes(q) ||
        (v.location || '').toLowerCase().includes(q)
      )
    })

    return [...list].sort((a, b) => {
      switch (sortBy) {
        case 'uploaded_asc':
          return new Date(a.uploaded_at) - new Date(b.uploaded_at)
        case 'recorded_desc':
          return new Date(b.recorded_at || 0) - new Date(a.recorded_at || 0)
        case 'name_asc':
          return a.filename.localeCompare(b.filename)
        case 'duration_desc':
          return (b.duration_sec || 0) - (a.duration_sec || 0)
        default:
          return new Date(b.uploaded_at) - new Date(a.uploaded_at)
      }
    })
  }, [videos, query, statusFilter, cameraFilter, sortBy])

  const counts = useMemo(() => {
    const map = { all: videos.length, Completed: 0, Processing: 0, Queued: 0, Uploaded: 0, Failed: 0 }
    videos.forEach((v) => {
      if (map[v.status] != null) map[v.status] += 1
    })
    return map
  }, [videos])

  const confirmDelete = async () => {
    if (!pendingDelete) return
    await deleteVideoById(pendingDelete.video_id)
    toast.success(`Removed "${pendingDelete.filename}" from the library.`)
    setPendingDelete(null)
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto bg-white thin-scroll">
      <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-8 sm:py-8">
        {/* Header */}
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-[#F1F0F6] pb-5">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-lavender-600">
              Pre-Recorded Archive
            </p>
            <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] text-[#151522]">
              Video Library
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Manage uploaded CCTV recordings, track indexing status, and inspect clips.
            </p>
          </div>
          <Button size="sm" onClick={() => navigate('/upload')}>
            <UploadCloud className="h-4 w-4" />
            Upload Video
          </Button>
        </div>

        {/* Status Quick Summary Chips */}
        <div className="mb-4 flex flex-wrap items-center gap-2">
          {['all', 'Completed', 'Processing', 'Queued', 'Uploaded', 'Failed'].map((status) => (
            <button
              key={status}
              type="button"
              onClick={() => setStatusFilter(status)}
              className={cn(
                'inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition-colors',
                statusFilter === status
                  ? 'border-lavender-300 bg-lavender-50 text-lavender-700'
                  : 'border-[#EAE9F2] bg-white text-[#57576E] hover:bg-[#F7F6FC]'
              )}
            >
              <span>{status === 'all' ? 'All recordings' : status}</span>
              <span className="rounded-full bg-black/5 px-1.5 py-0.2 font-mono text-[10px]">
                {counts[status]}
              </span>
            </button>
          ))}
        </div>

        {/* Search, Filters & Sort Toolbar */}
        <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by filename, camera, or location..."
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

            <Select value={sortBy} onValueChange={setSortBy}>
              <SelectTrigger className="h-10 w-[200px]">
                <ArrowUpDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                <SelectValue placeholder="Sort by" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="uploaded_desc">Newest uploaded</SelectItem>
                <SelectItem value="uploaded_asc">Oldest uploaded</SelectItem>
                <SelectItem value="recorded_desc">Recording date</SelectItem>
                <SelectItem value="name_asc">Filename (A–Z)</SelectItem>
                <SelectItem value="duration_desc">Longest duration</SelectItem>
              </SelectContent>
            </Select>

            <div className="inline-flex h-10 items-center rounded-xl border border-[#EAE9F2] bg-[#F7F6FC] p-1">
              <button
                type="button"
                onClick={() => setViewMode('grid')}
                className={cn(
                  'flex h-8 w-8 items-center justify-center rounded-lg transition-colors',
                  viewMode === 'grid'
                    ? 'bg-white text-lavender-700 shadow-xs'
                    : 'text-muted-foreground hover:text-foreground'
                )}
                aria-label="Grid view"
              >
                <Grid className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setViewMode('list')}
                className={cn(
                  'flex h-8 w-8 items-center justify-center rounded-lg transition-colors',
                  viewMode === 'list'
                    ? 'bg-white text-lavender-700 shadow-xs'
                    : 'text-muted-foreground hover:text-foreground'
                )}
                aria-label="List view"
              >
                <List className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>

        {/* Videos Grid or Table List */}
        {filteredVideos.length === 0 ? (
          <EmptyState
            icon={FileVideo}
            title="No videos match your filters"
            description="Adjust your search term or upload a new pre-recorded CCTV video to populate the archive."
            action={
              <Button variant="outline" size="sm" onClick={() => { setQuery(''); setStatusFilter('all'); setCameraFilter('all') }}>
                Reset filters
              </Button>
            }
          />
        ) : viewMode === 'grid' ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filteredVideos.map((vid) => (
              <article
                key={vid.video_id}
                className="group flex flex-col overflow-hidden rounded-2xl border border-[#EAE9F2] bg-white shadow-card transition-all hover:border-lavender-200 hover:shadow-card-hover"
              >
                <button
                  type="button"
                  onClick={() => navigate(`/videos/${vid.video_id}`)}
                  className="block w-full text-left focus:outline-none"
                >
                  <EvidenceThumbnail
                    src={vid.thumbnail_url}
                    alt={vid.title || vid.filename}
                    cameraId={vid.camera_id}
                    durationSec={vid.duration_sec}
                    showPlayOverlay
                  />
                </button>

                <div className="flex flex-1 flex-col p-4">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <VideoStatusBadge status={vid.status} />
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {vid.format} · {formatFileSize(vid.file_size_bytes)}
                    </span>
                  </div>

                  <h2 className="truncate text-[14px] font-semibold text-[#181826]" title={vid.filename}>
                    {vid.filename}
                  </h2>
                  <p className="mt-0.5 flex items-center gap-1.5 truncate text-xs text-muted-foreground">
                    <Camera className="h-3.5 w-3.5 shrink-0" />
                    <span>{vid.camera_name}</span>
                  </p>

                  {vid.track_counts && (
                    <p className="my-2 text-xs font-medium text-lavender-700">{trackSummary(vid.track_counts)}</p>
                  )}

                  {vid.status === 'Processing' && (
                    <div className="mt-2.5 space-y-1">
                      <Progress value={vid.progress || 0} className="h-1.5" />
                      <p className="text-[11px] text-lavender-700">
                        Processing… {vid.progress || 0}%
                      </p>
                    </div>
                  )}

                  {vid.status === 'Failed' && vid.error_message && (
                    <p className="mt-2 line-clamp-2 rounded-lg bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-700">
                      {vid.error_message}
                    </p>
                  )}

                  <div className="mt-auto pt-3 flex items-center justify-between border-t border-[#F1F0F6] text-[11px] text-muted-foreground">
                    <span className="flex items-center gap-1">
                      <Calendar className="h-3 w-3" />
                      Rec: {formatShortDate(vid.recorded_at)}
                    </span>
                    <span>Up: {formatShortDate(vid.uploaded_at)}</span>
                  </div>

                  <div className="mt-3 flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => navigate(`/videos/${vid.video_id}`)}
                      className="flex-1 rounded-xl text-xs"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      View
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      onClick={() => setPendingDelete(vid)}
                      className="rounded-xl text-muted-foreground hover:bg-rose-50 hover:text-destructive"
                      aria-label={`Delete ${vid.filename}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="overflow-hidden rounded-2xl border border-[#EAE9F2] bg-white">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#EFEFF5] bg-[#FAFAFD] text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  <tr>
                    <th className="px-4 py-3">Video</th>
                    <th className="px-4 py-3">Camera</th>
                    <th className="px-4 py-3">Recorded</th>
                    <th className="px-4 py-3">Duration</th>
                    <th className="px-4 py-3">Uploaded</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F2F1F7]">
                  {filteredVideos.map((vid) => (
                    <tr key={vid.video_id} className="transition-colors hover:bg-[#FAF9FE]">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <div className="w-20 shrink-0 overflow-hidden rounded-lg">
                            <EvidenceThumbnail src={vid.thumbnail_url} alt={vid.filename} compact />
                          </div>
                          <div className="min-w-0">
                            <p className="truncate font-medium text-[#1A1A29] max-w-[200px]">
                              {vid.filename}
                            </p>
                            <p className="text-[11px] text-muted-foreground">
                              {vid.format} · {formatFileSize(vid.file_size_bytes)}
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-xs text-[#45455C]">
                        <p className="font-medium text-[#222234]">{vid.camera_name}</p>
                        <p className="text-[11px] text-muted-foreground">{vid.camera_id}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-muted-foreground whitespace-nowrap">
                        {formatShortDate(vid.recorded_at)}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-[#3F3F55] whitespace-nowrap">
                        {formatDuration(vid.duration_sec)}
                      </td>
                      <td className="px-4 py-3 text-xs text-muted-foreground whitespace-nowrap">
                        {formatShortDate(vid.uploaded_at)}
                      </td>
                      <td className="px-4 py-3">
                        <VideoStatusBadge status={vid.status} />
                        {vid.track_counts && (
                          <p className="mt-1 text-xs text-muted-foreground">{trackSummary(vid.track_counts)}</p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => navigate(`/videos/${vid.video_id}`)}
                            className="h-8 rounded-lg px-2.5 text-xs"
                          >
                            View
                          </Button>
                          <Button
                            size="icon-sm"
                            variant="ghost"
                            onClick={() => setPendingDelete(vid)}
                            className="text-muted-foreground hover:bg-rose-50 hover:text-destructive"
                            aria-label={`Delete ${vid.filename}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Delete confirmation dialog */}
      <Dialog open={Boolean(pendingDelete)} onOpenChange={(open) => !open && setPendingDelete(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete recording?</DialogTitle>
            <DialogDescription>
              This will remove{' '}
              <span className="font-medium text-foreground">{pendingDelete?.filename}</span>{' '}
              {settings.useMockData
                ? 'and any associated mock evidence records from this browser session.'
                : 'and its associated tracking session, detected events, snapshots, and clips from PostgreSQL and local storage.'}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setPendingDelete(null)}>
              Cancel
            </Button>
            <Button variant="destructive" onClick={confirmDelete}>
              Delete video
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
