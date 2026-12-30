import React from 'react'
import { Link } from 'react-router-dom'
import { Film, MessageCircle, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { VideoStatus } from '@/components/layout/AppShell'
import { Library, RowActions, WelcomePage } from '@/components/shared/Library'
import { useTracer, pending } from '@/context/TracerContext'
import { formatDuration, formatShortDate } from '@/lib/utils'

function UploadLink() {
  return (
    <Button asChild>
      <Link to="/upload">
        <Plus />
        Upload video
      </Link>
    </Button>
  )
}

export function VideoLibraryPage() {
  const { videos, offline, removeVideo } = useTracer()
  if (!videos.length)
    return (
      <WelcomePage
        heading={
          offline ? (
            <>
              Videos <em>unavailable</em>
            </>
          ) : (
            <>
              No videos <em>yet</em>
            </>
          )
        }
      >
        {!offline && <UploadLink />}
      </WelcomePage>
    )
  return (
    <Library
      heading={
        <>
          Your <em>videos</em>
        </>
      }
      tools={<UploadLink />}
    >
      {videos.map((v) => {
        const title = v.title || v.filename
        return (
          <article className="row recording" key={v.video_id}>
            <Link to={'/videos/' + v.video_id} className="library-entry" title={title}>
              <span className="still">
                <Film size={21} />
                {v.thumbnail_url && (
                  <img
                    src={v.thumbnail_url}
                    loading="lazy"
                    alt=""
                    onError={(e) => (e.currentTarget.hidden = true)}
                  />
                )}
                {v.duration_sec > 0 && <span>{formatDuration(v.duration_sec)}</span>}
              </span>
              <div className="entry-copy">
                <h2>{title}</h2>
                <p>
                  {v.duration_sec > 0 && (
                    <span className="compact-duration">{formatDuration(v.duration_sec)} · </span>
                  )}
                  {[v.camera_name, v.uploaded_at && formatShortDate(v.uploaded_at)]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              </div>
              <span className="video-state">
                <VideoStatus video={v} />
              </span>
            </Link>
            {v.status === 'Completed' && (
              <Button asChild variant="secondary" size="sm">
                <Link
                  className="ask-video"
                  to={'/?video=' + v.video_id}
                  aria-label={'Ask a question about ' + title}
                >
                  <MessageCircle />
                  Ask<span> a question</span>
                </Link>
              </Button>
            )}
            {!pending(v) && <RowActions title={title} onDelete={() => removeVideo(v.video_id)} />}
          </article>
        )
      })}
    </Library>
  )
}
