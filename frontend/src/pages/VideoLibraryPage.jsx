import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { Film, MessageCircle, Upload, Trash2, LoaderCircle } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { VideoStatus } from '@/components/layout/AppShell'
import { useTracer, pending } from '@/context/TracerContext'
import { formatDuration, formatShortDate } from '@/lib/utils'

export function VideoLibraryPage() {
  const { videos, offline, removeVideo } = useTracer()
  const [deleting, setDeleting] = useState(null)
  async function remove(v) {
    if (!confirm('Delete “' + v.title + '” and its search results? This cannot be undone.')) return
    setDeleting(v.video_id)
    try {
      await removeVideo(v.video_id)
    } catch {
      toast.error('Could not delete this video. Try again.')
    } finally {
      setDeleting(null)
    }
  }
  return (
    <div className="page">
      <div className="wrap library">
        <div className="flex items-center justify-between mb-8">
          <h1 className="!mb-0">Videos</h1>
          <Button asChild>
            <Link to="/upload">
              <Upload />
              Upload video
            </Link>
          </Button>
        </div>
        {!videos.length && (
          <p className="empty blank">
            <Film size={26} />
            {offline ? 'Couldn’t load videos.' : 'No videos yet.'}
          </p>
        )}
        {videos.map((v) => (
          <div key={v.video_id} className="row">
            <Link to={'/videos/' + v.video_id} className="video-entry">
              {v.thumbnail_url ? (
                <img className="still" src={v.thumbnail_url} alt="" />
              ) : (
                <span className="still">
                  <Film size={20} />
                </span>
              )}
              <div className="min-w-0 flex-1">
                <h2 className="truncate font-semibold">{v.title || v.filename}</h2>
                <p className="text-muted-foreground truncate">
                  {v.camera_name} · {formatDuration(v.duration_sec)} ·{' '}
                  {formatShortDate(v.uploaded_at)}
                </p>
              </div>
              <span className="video-state">
                <VideoStatus video={v} />
              </span>
            </Link>
            {v.status === 'Completed' && (
              <Button asChild variant="secondary" size="sm">
                <Link to={'/?video=' + v.video_id} aria-label={'Ask a question about ' + v.title}>
                  <MessageCircle /> <span className="hidden sm:inline">Ask a question</span>
                  <span className="sm:hidden">Ask</span>
                </Link>
              </Button>
            )}
            {!pending(v) && (
              <button
                disabled={!!deleting}
                className="icon"
                aria-label={'Delete ' + v.title}
                onClick={() => remove(v)}
              >
                {deleting === v.video_id ? (
                  <LoaderCircle className="animate-spin" size={17} />
                ) : (
                  <Trash2 size={17} />
                )}
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
