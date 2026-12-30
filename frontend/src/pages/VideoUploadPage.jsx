import React, { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { WelcomePage } from '@/components/shared/Library'
import { Upload, FileVideo, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useTracer } from '@/context/TracerContext'
import { formatFileSize } from '@/lib/utils'
import { Busy } from '@/components/layout/AppShell'

function FilePreview({ file }) {
  const [url, setUrl] = useState('')
  const [loaded, setLoaded] = useState(false)
  useEffect(() => {
    const src = URL.createObjectURL(file)
    setUrl(src)
    return () => URL.revokeObjectURL(src)
  }, [file])
  return (
    <span className="file-preview" aria-hidden="true">
      {!loaded && <FileVideo size={21} />}
      {url && (
        <video
          src={url}
          muted
          playsInline
          preload="metadata"
          onLoadedMetadata={(e) => {
            if (e.currentTarget.duration > 0)
              e.currentTarget.currentTime = Math.min(0.4, e.currentTarget.duration / 2)
          }}
          onLoadedData={() => setLoaded(true)}
          onError={() => setLoaded(false)}
          className={loaded ? 'is-visible' : ''}
        />
      )}
    </span>
  )
}

export function VideoUploadPage() {
  return (
    <WelcomePage
      icon={Upload}
      heading={
        <>
          Upload <em>a video</em>
        </>
      }
    >
      <div className="upload-panel first-upload text-left">
        <UploadForm standalone />
      </div>
    </WelcomePage>
  )
}

export function UploadForm({ standalone = false }) {
  const { cameras, upload, addVideo, offline } = useTracer()
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [drag, setDrag] = useState(false)
  const input = useRef()
  const mounted = useRef(false)
  const navigate = useNavigate()
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])
  function choose(files) {
    setDrag(false)
    if (!files.length) return
    if (files.length !== 1 || !files[0].size || !/[.]mp4$/i.test(files[0].name))
      return setError('Choose one non-empty MP4 video.')
    setError('')
    setFile(files[0])
  }
  async function submit(e) {
    e.preventDefault()
    const { cameraId, title, recordedAt } = Object.fromEntries(new FormData(e.currentTarget))
    const video = await addVideo(file, {
      cameraId,
      title: title.trim(),
      recordedAt: recordedAt && new Date(recordedAt).toISOString(),
    })
    if (video && mounted.current) navigate('/?video=' + video.video_id)
  }
  return upload ? (
    <div role="status" className="transfer space-y-4">
      <Busy>
        {upload.progress === 100 ? 'Saving video…' : 'Uploading ' + upload.progress + '%'}
      </Busy>
      <p className="truncate">{upload.name}</p>
      <progress className="w-full accent-violet-500" value={upload.progress} max={100} />
      <p>Keep this tab open until the upload finishes.</p>
    </div>
  ) : (
    <form onSubmit={submit} className="space-y-6">
      {!file ? (
        <>
          <input
            type="file"
            accept=".mp4,video/mp4"
            hidden
            ref={input}
            onChange={(e) => {
              choose(e.target.files)
              e.target.value = ''
            }}
          />
          <button
            type="button"
            data-dragging={drag}
            className={'drop ' + (drag ? 'bg-violet-100' : 'bg-[#faf9fe]')}
            onDragOver={(e) => {
              e.preventDefault()
              setDrag(true)
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => {
              e.preventDefault()
              choose(e.dataTransfer.files)
            }}
            onClick={() => input.current.click()}
          >
            <strong>
              {drag ? 'Drop to select' : standalone ? 'Choose video' : 'Upload video'}
            </strong>
            <span className="text-muted-foreground text-sm">
              {standalone ? 'Or drop an MP4 here' : 'Choose an MP4 or drop it here'}
            </span>
          </button>
        </>
      ) : (
        <>
          <div className="selected-file flex items-center gap-3 rounded-xl bg-secondary p-3">
            <FilePreview file={file} />
            <div className="min-w-0 flex-1">
              <p className="truncate">{file.name}</p>
              <small>{formatFileSize(file.size)}</small>
            </div>
            <button
              className="icon"
              type="button"
              aria-label="Remove file"
              onClick={() => setFile(null)}
            >
              <X size={17} />
            </button>
          </div>
          <label className="field">
            Camera
            <select
              required
              name="cameraId"
              defaultValue={cameras.length === 1 ? cameras[0].camera_id : ''}
            >
              <option value="" disabled>
                Select a camera
              </option>
              {cameras.map((c) => (
                <option key={c.camera_id} value={c.camera_id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <details>
            <summary>Optional details</summary>
            <label className="field">
              Video title
              <input name="title" defaultValue={file.name.slice(0, -4)} />
            </label>
            <label className="field">
              Recording date and time
              <input type="datetime-local" name="recordedAt" />
            </label>
          </details>
          <Button disabled={offline || !cameras.length} className="w-full">
            Upload and process
          </Button>
        </>
      )}
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      {!cameras.length && (
        <p className="text-muted-foreground text-sm">
          {offline
            ? 'Reconnect to upload a video.'
            : 'An active camera is required to upload a video.'}
        </p>
      )}
    </form>
  )
}
