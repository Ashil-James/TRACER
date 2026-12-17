import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import {
  AlertCircle,
  CheckCircle2,
  FileVideo,
  Film,
  Loader2,
  PlayCircle,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { VideoStatusBadge } from '@/components/shared/StatusBadge'
import { useTracer } from '@/context/TracerContext'
import { cn, formatDateTime, formatFileSize } from '@/lib/utils'

const MOCK_ACCEPTED_EXTENSIONS = ['mp4', 'avi', 'mov']

function isSupportedVideo(file, useMockData) {
  const ext = file.name.split('.').pop()?.toLowerCase()
  if (!useMockData) return ext === 'mp4'
  return MOCK_ACCEPTED_EXTENSIONS.includes(ext)
}

export function VideoUploadPage() {
  const navigate = useNavigate()
  const inputRef = useRef(null)
  const { cameras, videos, uploadNewVideo, advanceVideoStatus, settings, syncError } = useTracer()

  const [dragActive, setDragActive] = useState(false)
  const [selectedFile, setSelectedFile] = useState(null)
  const [fileError, setFileError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)

  const [videoName, setVideoName] = useState('')
  const [cameraPreset, setCameraPreset] = useState('')
  const [customCameraId, setCustomCameraId] = useState('')
  const [cameraName, setCameraName] = useState('')
  const [location, setLocation] = useState('')
  const [recordedAt, setRecordedAt] = useState('')

  useEffect(() => {
    if (cameras.length === 0) return
    if (!cameraPreset || (cameraPreset !== 'custom' && !cameras.some((c) => c.camera_id === cameraPreset))) {
      const first = cameras[0]
      setCameraPreset(first.camera_id)
      setCameraName(first.name || first.camera_id)
      setLocation(first.location || '')
    }
  }, [cameras, cameraPreset])

  const handleFilePicked = (file) => {
    setFileError('')
    if (!file) return
    if (!isSupportedVideo(file, settings.useMockData)) {
      setFileError(
        settings.useMockData
          ? `Unsupported file format (${file.name}). Please choose an MP4, AVI, or MOV pre-recorded video.`
          : `Unsupported file format (${file.name}). Pipeline A requires a pre-recorded .mp4 file.`
      )
      return
    }
    setSelectedFile(file)
    setUploadProgress(0)
    if (!videoName.trim()) {
      setVideoName(file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '))
    }
  }

  const handleCameraPresetChange = (value) => {
    setCameraPreset(value)
    if (value === 'custom') {
      setCameraName('')
      setLocation('')
      return
    }
    const found = cameras.find((c) => c.camera_id === value)
    if (found) {
      setCameraName(found.name)
      setLocation(found.location)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    e.stopPropagation()
    setDragActive(false)
    const file = e.dataTransfer?.files?.[0]
    handleFilePicked(file)
  }

  const clearSelectedFile = () => {
    setSelectedFile(null)
    setFileError('')
    setUploadProgress(0)
    if (inputRef.current) inputRef.current.value = ''
  }

  const handleUploadSubmit = async (e) => {
    e.preventDefault()
    if (!selectedFile) {
      setFileError('Please select a pre-recorded video file to upload.')
      return
    }
    const effectiveCameraId = cameraPreset === 'custom' ? customCameraId.trim() : cameraPreset
    if (!effectiveCameraId) {
      toast.error('Please enter a camera ID before uploading.')
      return
    }

    setUploading(true)
    setUploadProgress(6)
    try {
      const record = await uploadNewVideo(
        selectedFile,
        {
          title: videoName.trim() || selectedFile.name.replace(/\.[^.]+$/, ''),
          cameraId: effectiveCameraId,
          cameraName: cameraName.trim() || effectiveCameraId,
          location: location.trim() || 'Unspecified location',
          recordedAt: recordedAt ? new Date(recordedAt).toISOString() : new Date().toISOString(),
        },
        (pct) => setUploadProgress(pct)
      )

      toast.success(`Uploaded "${record.filename}"`, {
        description: settings.useMockData
          ? 'Added to your local demo Video Library. Processing status preview is simulated.'
          : `Job ${record.job_id ? record.job_id.slice(0, 8) : ''} queued for Pipeline A processing.`,
      })

      clearSelectedFile()
      setVideoName('')
      setRecordedAt('')

      // In demo mode, optionally step the newly uploaded record through Processing -> Completed
      if (settings.useMockData) {
        setTimeout(() => {
          advanceVideoStatus(record.video_id, 'Processing', { progress: 48 })
        }, 1200)
        setTimeout(() => {
          advanceVideoStatus(record.video_id, 'Processing', { progress: 82 })
        }, 2800)
        setTimeout(() => {
          advanceVideoStatus(record.video_id, 'Completed', { progress: 100 })
        }, 4400)
      }
    } catch (err) {
      toast.error(err.message || 'Upload failed. Please try again.')
      setUploadProgress(0)
    } finally {
      setUploading(false)
    }
  }

  const recentVideos = videos.slice(0, 5)

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto bg-white thin-scroll">
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-8 sm:py-8">
        {/* Page Header */}
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-[#F1F0F6] pb-5">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-lavender-600">
              Archive Ingestion
            </p>
            <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] text-[#151522]">
              Upload Recorded Video
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {settings.useMockData
                ? 'Add pre-recorded CCTV exports (MP4, AVI, MOV) with camera metadata for temporal indexing. Live streams are not supported.'
                : 'Upload a pre-recorded CCTV MP4 to run MOG2 motion filtering, YOLO object detection, ByteTrack tracking, and zone event generation.'}
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => navigate('/videos')}>
            <Film className="h-4 w-4" />
            Open Video Library
          </Button>
        </div>

        {syncError && !settings.useMockData && (
          <div className="mb-5 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-xs text-amber-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              Backend connection error: {syncError}. Make sure FastAPI is running on{' '}
              <code className="font-mono">{settings.apiBaseUrl}</code>.
            </span>
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Upload Form Column */}
          <form onSubmit={handleUploadSubmit} className="space-y-5 lg:col-span-7">
            {/* Drag-and-Drop Dropzone */}
            <div
              onDragOver={(e) => {
                e.preventDefault()
                setDragActive(true)
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              className={cn(
                'relative flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-all duration-150',
                dragActive
                  ? 'border-lavender-400 bg-lavender-50/70'
                  : selectedFile
                    ? 'border-lavender-200 bg-[#FAF9FE]'
                    : 'border-[#DFDEF0] bg-[#FAFAFD] hover:border-lavender-300 hover:bg-lavender-50/30'
              )}
            >
              <input
                ref={inputRef}
                type="file"
                accept={settings.useMockData ? '.mp4,.avi,.mov,video/mp4,video/x-msvideo,video/quicktime' : '.mp4,video/mp4'}
                className="sr-only"
                onChange={(e) => handleFilePicked(e.target.files?.[0])}
                disabled={uploading}
              />

              {!selectedFile ? (
                <>
                  <div className="mb-3.5 flex h-12 w-12 items-center justify-center rounded-2xl bg-lavender-100/90 text-lavender-600 shadow-xs">
                    <UploadCloud className="h-6 w-6" />
                  </div>
                  <p className="text-[14.5px] font-semibold text-[#1B1B2B]">
                    Drag &amp; drop a pre-recorded CCTV video here
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {settings.useMockData ? (
                      <>
                        Supports <span className="font-medium text-foreground">MP4</span>,{' '}
                        <span className="font-medium text-foreground">AVI</span>, and{' '}
                        <span className="font-medium text-foreground">MOV</span> (subject to backend codec support)
                      </>
                    ) : (
                      <>
                        Supports <span className="font-medium text-foreground">MP4</span> pre-recorded CCTV recordings
                      </>
                    )}
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="mt-4 rounded-xl bg-white"
                    onClick={() => inputRef.current?.click()}
                  >
                    Browse files
                  </Button>
                </>
              ) : (
                <div className="w-full space-y-3 text-left">
                  <div className="flex items-center gap-3 rounded-xl border border-[#E5E3F3] bg-white p-3.5 shadow-xs">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-lavender-50 text-lavender-600">
                      <FileVideo className="h-5 w-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[13.5px] font-semibold text-[#1B1B2B]">
                        {selectedFile.name}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {formatFileSize(selectedFile.size)} ·{' '}
                        {selectedFile.name.split('.').pop()?.toUpperCase()}
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      disabled={uploading}
                      onClick={clearSelectedFile}
                      className="text-muted-foreground hover:bg-rose-50 hover:text-destructive"
                      aria-label="Remove selected file"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>

                  {uploading || uploadProgress > 0 ? (
                    <div className="space-y-1.5 pt-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="flex items-center gap-1.5 font-medium text-lavender-700">
                          {uploadProgress < 100 ? (
                            <>
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              Uploading recording…
                            </>
                          ) : (
                            <>
                              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                              Upload complete
                            </>
                          )}
                        </span>
                        <span className="font-mono text-muted-foreground">{uploadProgress}%</span>
                      </div>
                      <Progress value={uploadProgress} />
                    </div>
                  ) : (
                    <div className="flex justify-center">
                      <button
                        type="button"
                        onClick={() => inputRef.current?.click()}
                        className="text-xs font-medium text-lavender-600 hover:underline"
                      >
                        Choose a different video file
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>

            {fileError && (
              <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-2.5 text-xs text-rose-700">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{fileError}</span>
              </div>
            )}

            {/* Metadata Form */}
            <Card className="border-[#EAE9F2] shadow-xs">
              <CardHeader className="pb-3">
                <CardTitle className="text-[15px]">Video Metadata</CardTitle>
                <CardDescription className="text-xs">
                  Provide recording details to improve natural-language filtering and traceability.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="video-name">Video name</Label>
                  <Input
                    id="video-name"
                    value={videoName}
                    onChange={(e) => setVideoName(e.target.value)}
                    placeholder="e.g., Main Gate Morning Recording"
                    disabled={uploading}
                  />
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="camera-preset">Camera ID / preset</Label>
                    <Select
                      value={cameraPreset}
                      onValueChange={handleCameraPresetChange}
                      disabled={uploading}
                    >
                      <SelectTrigger id="camera-preset">
                        <SelectValue placeholder="Select camera" />
                      </SelectTrigger>
                      <SelectContent>
                        {cameras.map((cam) => (
                          <SelectItem key={cam.camera_id} value={cam.camera_id}>
                            {cam.name} ({cam.camera_id})
                          </SelectItem>
                        ))}
                        {settings.useMockData && (
                          <SelectItem value="custom">Custom camera ID…</SelectItem>
                        )}
                      </SelectContent>
                    </Select>
                  </div>

                  {cameraPreset === 'custom' ? (
                    <div className="space-y-1.5">
                      <Label htmlFor="custom-cam-id">Custom camera ID</Label>
                      <Input
                        id="custom-cam-id"
                        value={customCameraId}
                        onChange={(e) => setCustomCameraId(e.target.value)}
                        placeholder="e.g., cam_south_entry"
                        disabled={uploading}
                      />
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      <Label htmlFor="camera-name">Camera display name</Label>
                      <Input
                        id="camera-name"
                        value={cameraName}
                        onChange={(e) => setCameraName(e.target.value)}
                        placeholder="e.g., Main Gate Entrance"
                        disabled={uploading}
                      />
                    </div>
                  )}
                </div>

                {cameraPreset === 'custom' && (
                  <div className="space-y-1.5">
                    <Label htmlFor="camera-name-custom">Camera display name</Label>
                    <Input
                      id="camera-name-custom"
                      value={cameraName}
                      onChange={(e) => setCameraName(e.target.value)}
                      placeholder="e.g., South Courtyard Entrance"
                      disabled={uploading}
                    />
                  </div>
                )}

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="video-location">Location</Label>
                    <Input
                      id="video-location"
                      value={location}
                      onChange={(e) => setLocation(e.target.value)}
                      placeholder="e.g., Building A - North Gate"
                      disabled={uploading}
                    />
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="recorded-at">Recording date / time (optional)</Label>
                    <Input
                      id="recorded-at"
                      type="datetime-local"
                      value={recordedAt}
                      onChange={(e) => setRecordedAt(e.target.value)}
                      disabled={uploading}
                    />
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2.5 pt-2">
                  {selectedFile && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={clearSelectedFile}
                      disabled={uploading}
                    >
                      Clear
                    </Button>
                  )}
                  <Button type="submit" disabled={!selectedFile || uploading}>
                    {uploading ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Uploading…
                      </>
                    ) : (
                      <>
                        <UploadCloud className="h-4 w-4" />
                        Upload Video
                      </>
                    )}
                  </Button>
                </div>
              </CardContent>
            </Card>
          </form>

          {/* Processing Status Queue Column */}
          <div className="space-y-4 lg:col-span-5">
            <Card className="border-[#EAE9F2] shadow-xs">
              <CardHeader className="pb-3">
                <CardTitle className="text-[15px]">Processing Pipeline</CardTitle>
                <CardDescription className="text-xs">
                  Status lifecycle for uploaded recordings:{' '}
                  <span className="font-medium text-foreground">
                    Uploaded / Queued → Processing → Completed
                  </span>{' '}
                  (or Failed).
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {recentVideos.length === 0 ? (
                  <p className="py-6 text-center text-xs text-muted-foreground">
                    No recordings uploaded yet. Upload an MP4 to start processing.
                  </p>
                ) : (
                  recentVideos.map((vid) => (
                    <div
                      key={vid.video_id}
                      className="rounded-xl border border-[#EFEFF5] bg-[#FAFAFD] p-3 transition-colors hover:border-lavender-200"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-[13px] font-medium text-[#1C1C2C]">
                            {vid.filename}
                          </p>
                          <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                            {vid.camera_name} · {formatDateTime(vid.uploaded_at)}
                          </p>
                        </div>
                        <VideoStatusBadge status={vid.status} />
                      </div>

                      {vid.status === 'Queued' && (
                        <p className="mt-2 text-[10.5px] text-lavender-700">
                          Queued for background vision processing…
                        </p>
                      )}

                      {vid.status === 'Processing' && (
                        <div className="mt-2.5 space-y-1">
                          <Progress value={vid.progress || 0} className="h-1.5" />
                          <p className="text-[10.5px] text-lavender-700">
                            Processing detections &amp; tracks… {vid.progress || 0}%
                            {vid.events_detected > 0 ? ` · ${vid.events_detected} events` : ''}
                          </p>
                        </div>
                      )}

                      {vid.status === 'Completed' && vid.events_detected != null && !settings.useMockData && (
                        <p className="mt-2 text-[10.5px] text-emerald-700">
                          Processed {vid.frames_read || vid.frame_count} frames ({vid.events_detected}{' '}
                          {vid.events_detected === 1 ? 'event' : 'events'} detected)
                        </p>
                      )}

                      {vid.status === 'Failed' && vid.error_message && (
                        <p className="mt-2 rounded-lg bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-700">
                          {vid.error_message}
                        </p>
                      )}

                      <div className="mt-2.5 flex items-center justify-between gap-2">
                        <span className="text-[11px] text-muted-foreground">
                          {formatFileSize(vid.file_size_bytes)} · {vid.format}
                          {vid.resolution && vid.resolution !== '—' ? ` · ${vid.resolution}` : ''}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {(vid.is_local_upload || vid.video_url || vid.clip_url) && vid.status === 'Completed' ? (
                            <button
                              type="button"
                              onClick={() => navigate(`/videos/${vid.video_id}`)}
                              className="inline-flex items-center gap-1 text-[11px] font-medium text-lavender-600 hover:underline"
                            >
                              <PlayCircle className="h-3.5 w-3.5" />
                              Play video
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => navigate(`/videos/${vid.video_id}`)}
                              className="text-[11px] font-medium text-[#52526B] hover:text-lavender-600 hover:underline"
                            >
                              View details
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            {settings.useMockData && (
              <div className="rounded-2xl border border-lavender-200/70 bg-lavender-50/55 p-4 text-xs leading-relaxed text-[#4E4570]">
                <p className="font-semibold text-lavender-700">Demo Upload Behavior</p>
                <p className="mt-1">
                  Files you upload here stay in your browser session so you can play them back in
                  the Video Player immediately. Processing progress is simulated until the FastAPI
                  backend is connected.
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
