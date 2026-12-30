import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { Film, Upload, Trash2, LoaderCircle } from 'lucide-react'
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
      <div className="wrap">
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
          <p className="empty">{offline ? 'Couldn’t load videos.' : 'No videos yet.'}</p>
        )}
        {videos.map((v) => (
          <div key={v.video_id} className="row">
            <Link
              to={'/videos/' + v.video_id}
              className="flex flex-wrap items-center min-w-0 flex-1 gap-3"
            >
              {v.thumbnail_url ? (
                <img
                  className="hidden sm:block object-cover w-24 aspect-video rounded-lg"
                  src={v.thumbnail_url}
                  alt=""
                />
              ) : (
                <Film className="hidden sm:block" />
              )}
              <div className="flex-1 min-w-[55%] max-w-full overflow-hidden">
                <h2 className="truncate font-semibold">{v.title || v.filename}</h2>
                <p className="text-muted-foreground truncate">
                  {v.camera_name} · {formatDuration(v.duration_sec)} ·{' '}
                  {formatShortDate(v.uploaded_at)}
                </p>
              </div>
              <VideoStatus video={v} />
            </Link>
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
