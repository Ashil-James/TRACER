import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import {
  Backpack,
  CarFront,
  ChevronDown,
  Download,
  FolderSearch,
  HelpCircle,
  Link2,
  MoreHorizontal,
  Plus,
  Shirt,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { TracerMark } from '@/components/shared/TracerLogo'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { ChatLoadingMessage, ChatMessage } from '@/components/chat/ChatMessage'
import { useTracer } from '@/context/TracerContext'
import { SUGGESTED_PROMPTS } from '@/data/mockData'

const PROMPT_ICONS = {
  Shirt,
  Backpack,
  CarFront,
}

export function InvestigationChatPage() {
  const navigate = useNavigate()
  const {
    cameras,
    evidence,
    videos,
    activeInvestigation,
    settings,
    isQuerying,
    sendMessage,
    startNewInvestigation,
    deleteInvestigationById,
  } = useTracer()

  const [draft, setDraft] = useState('')
  const [cameraScope, setCameraScope] = useState(settings.defaultCameraScope || 'all')
  const [crossCameraMode, setCrossCameraMode] = useState(false)
  const [eventType, setEventType] = useState('all')
  const [helpOpen, setHelpOpen] = useState(false)

  const bottomRef = useRef(null)
  const threadScrollRef = useRef(null)
  const prevThreadIdRef = useRef(null)
  const prevMessageCountRef = useRef(0)

  const evidenceById = useMemo(() => {
    const map = new Map()
    evidence.forEach((evt) => map.set(evt.event_id, evt))
    return map
  }, [evidence])

  const completedVideosCount = useMemo(
    () => videos.filter((v) => v.status === 'Completed').length,
    [videos]
  )

  const cameraScopeLabel = useMemo(() => {
    if (cameraScope === 'all') return 'All Indexed Videos'
    const found = cameras.find((c) => c.camera_id === cameraScope)
    return found ? found.name : cameraScope
  }, [cameraScope, cameras])

  const hasMessages = Boolean(activeInvestigation && activeInvestigation.messages.length > 0)

  useEffect(() => {
    const currentId = activeInvestigation?.id || null
    const count = activeInvestigation?.messages?.length || 0

    if (!hasMessages) {
      prevThreadIdRef.current = currentId
      prevMessageCountRef.current = 0
      return
    }

    if (prevThreadIdRef.current !== currentId) {
      // Newly opened thread from sidebar/history: start cleanly at the top
      if (threadScrollRef.current) {
        threadScrollRef.current.scrollTop = 0
      }
      prevThreadIdRef.current = currentId
      prevMessageCountRef.current = count
      return
    }

    // Same thread received a new message or started querying: scroll to bottom
    if (count > prevMessageCountRef.current || isQuerying) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
    }
    prevMessageCountRef.current = count
  }, [activeInvestigation?.id, activeInvestigation?.messages?.length, isQuerying, hasMessages])

  const handleSubmit = async (queryText) => {
    const text = (queryText ?? draft).trim()
    if (!text) return
    setDraft('')
    await sendMessage(text, {
      cameraScope,
      crossCameraMode,
      eventType,
    })
  }

  const handleExport = () => {
    if (!activeInvestigation) {
      toast.info('Start an investigation first to export a report.')
      return
    }
    const payload = {
      title: activeInvestigation.title,
      exported_at: new Date().toISOString(),
      mode: settings.useMockData ? 'demo-mock-data' : 'fastapi-backend',
      messages: activeInvestigation.messages.map((m) => ({
        role: m.role,
        content: m.content,
        created_at: m.created_at,
        evidence: (m.evidence_ids || []).map((id) => evidenceById.get(id)).filter(Boolean),
      })),
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `tracer-report-${activeInvestigation.id}.json`
    a.click()
    URL.revokeObjectURL(url)
    toast.success('Investigation report exported as JSON.')
  }

  const handleCopySummary = async () => {
    if (!activeInvestigation) {
      toast.info('No active investigation to copy yet.')
      return
    }
    const lines = activeInvestigation.messages.map(
      (m) => `${m.role === 'user' ? 'Investigator' : 'T.R.A.C.E.R.'}: ${m.content}`
    )
    try {
      await navigator.clipboard.writeText(lines.join('\n\n'))
      toast.success('Conversation summary copied to clipboard.')
    } catch {
      toast.error('Clipboard access unavailable in this browser context.')
    }
  }

  const landingPrompts = SUGGESTED_PROMPTS.slice(0, 3)

  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      {/* Top workspace header inspired by reference screenshot */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#F1F0F6] px-4 sm:px-6">
        <div className="flex items-center gap-2 min-w-0">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                className="inline-flex h-9 max-w-[230px] items-center gap-2 rounded-xl border border-[#EAE9F2] bg-white px-2.5 text-[13px] font-medium text-[#1D1D2C] shadow-[0_1px_2px_rgba(17,17,24,0.03)] transition-colors hover:border-lavender-200 hover:bg-[#FAF9FE]"
              >
                <TracerMark size="sm" className="h-5 w-5 rounded-md" />
                <span className="truncate">{cameraScopeLabel}</span>
                <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-64">
              <DropdownMenuLabel>Search Archive Scope</DropdownMenuLabel>
              <DropdownMenuItem onClick={() => setCameraScope('all')}>
                <span className="flex-1">All Indexed Videos ({completedVideosCount})</span>
                {cameraScope === 'all' && (
                  <span className="h-1.5 w-1.5 rounded-full bg-lavender-500" />
                )}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              {cameras.slice(0, 4).map((cam) => (
                <DropdownMenuItem
                  key={cam.camera_id}
                  onClick={() => setCameraScope(cam.camera_id)}
                >
                  <div className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate text-[13px] font-medium">{cam.name}</span>
                    <span className="truncate text-[11px] text-muted-foreground">{cam.location}</span>
                  </div>
                  {cameraScope === cam.camera_id && (
                    <span className="h-1.5 w-1.5 rounded-full bg-lavender-500" />
                  )}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          {settings.showDemoBadge && settings.useMockData && (
            <span className="hidden rounded-full border border-lavender-200/80 bg-lavender-50 px-2.5 py-0.5 text-[11px] font-medium text-lavender-700 sm:inline-flex">
              Demo Mode
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 sm:gap-2">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-sm" aria-label="More options">
                <MoreHorizontal className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-48">
              <DropdownMenuItem onClick={() => startNewInvestigation()}>
                <Plus className="h-4 w-4" />
                New Investigation
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => navigate('/evidence')}>
                <FolderSearch className="h-4 w-4" />
                Evidence Library
              </DropdownMenuItem>
              {activeInvestigation && (
                <>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    onClick={async () => {
                      await deleteInvestigationById(activeInvestigation.id)
                      toast.success('Investigation deleted.')
                    }}
                    className="text-destructive focus:bg-rose-50 focus:text-destructive"
                  >
                    <Trash2 className="h-4 w-4" />
                    Delete thread
                  </DropdownMenuItem>
                </>
              )}
            </DropdownMenuContent>
          </DropdownMenu>

          <Button
            variant="ghost"
            size="icon-sm"
            onClick={handleCopySummary}
            title="Copy conversation summary"
            aria-label="Copy conversation summary"
            className="hidden sm:inline-flex"
          >
            <Link2 className="h-4 w-4" />
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={handleExport}
            className="hidden rounded-xl px-3 text-[12.5px] sm:inline-flex"
          >
            <Download className="h-3.5 w-3.5" />
            Export report
          </Button>

          <Button
            size="sm"
            onClick={() => navigate('/upload')}
            className="rounded-xl px-3.5 text-[12.5px]"
          >
            <UploadCloud className="h-3.5 w-3.5" />
            <span>Upload Video</span>
          </Button>
        </div>
      </header>

      {/* Main Content Body */}
      {!hasMessages ? (
        /* Centered clean empty chatbot home mirroring screenshot (my-auto prevents mobile top clipping) */
        <div className="flex flex-1 flex-col items-center overflow-y-auto px-4 py-8 sm:px-8 thin-scroll">
          <div className="my-auto flex w-full max-w-[740px] flex-col items-center">
            {/* Glossy 3D lavender orb centerpiece */}
            <div className="tracer-orb-wrap mb-5">
              <div className="tracer-orb-halo" />
              <div className="tracer-orb" aria-hidden="true" />
            </div>

            <p className="text-[22px] font-medium tracking-[-0.015em] text-[#9A85EC] sm:text-[26px]">
              Hello, Investigator!
            </p>
            <h1 className="mt-1 text-center text-[26px] font-semibold tracking-[-0.025em] text-[#141421] sm:text-[34px]">
              What are you looking for today?
            </h1>
            <p className="mt-2.5 max-w-[540px] text-center text-[13.5px] leading-relaxed text-[#717188]">
              Search uploaded, pre-recorded CCTV recordings using natural language to retrieve
              evidence clips, detected objects, and grounded timestamps.
            </p>

            {/* Large central chatbot input */}
            <div className="mt-7 w-full">
              <ChatComposer
                value={draft}
                onChange={setDraft}
                onSubmit={handleSubmit}
                disabled={isQuerying}
                crossCameraMode={crossCameraMode}
                onToggleCrossCamera={() => setCrossCameraMode((prev) => !prev)}
                eventType={eventType}
                onEventTypeChange={setEventType}
                cameraScopeLabel={cameraScopeLabel}
              />
            </div>

            {/* 3 crisp suggested prompt cards below composer */}
            <div className="mt-5 grid w-full grid-cols-1 gap-3 sm:grid-cols-3">
              {landingPrompts.map((prompt) => {
                const Icon = PROMPT_ICONS[prompt.icon] || Shirt
                return (
                  <button
                    key={prompt.id}
                    type="button"
                    onClick={() => handleSubmit(prompt.query)}
                    className="group flex flex-col items-start rounded-2xl border border-[#ECEBF3] bg-white p-4 text-left shadow-[0_1px_2px_rgba(17,17,24,0.02)] transition-all duration-150 hover:border-lavender-200 hover:bg-[#FCFBFD] hover:shadow-card-hover"
                  >
                    <div className="mb-3 flex h-8 w-8 items-center justify-center rounded-xl bg-lavender-50 text-lavender-600 transition-colors group-hover:bg-lavender-100">
                      <Icon className="h-4 w-4" />
                    </div>
                    <h2 className="text-[13.5px] font-semibold text-[#1B1B2B]">
                      {prompt.title}
                    </h2>
                    <p className="mt-1 line-clamp-2 text-[12px] leading-relaxed text-[#7B7B92]">
                      {prompt.description}
                    </p>
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      ) : (
        /* Active Investigation Thread */
        <>
          <div ref={threadScrollRef} className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 thin-scroll">
            <div className="mx-auto max-w-[820px] space-y-6">
              {/* Thread title banner */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#F1F0F6] pb-3.5">
                <div className="min-w-0">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-lavender-600">
                    Active Investigation
                  </p>
                  <h1 className="truncate text-[17px] font-semibold text-[#171723]">
                    {activeInvestigation.title}
                  </h1>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => startNewInvestigation()}
                  className="rounded-xl text-xs"
                >
                  <Plus className="h-3.5 w-3.5" />
                  New search
                </Button>
              </div>

              {activeInvestigation.messages.map((msg) => (
                <ChatMessage key={msg.id} message={msg} evidenceById={evidenceById} />
              ))}

              {isQuerying && <ChatLoadingMessage />}
              <div ref={bottomRef} />
            </div>
          </div>

          <div className="shrink-0 border-t border-[#F1F0F6] bg-white/95 px-4 py-3.5 backdrop-blur-sm sm:px-8">
            <div className="mx-auto max-w-[820px]">
              <ChatComposer
                value={draft}
                onChange={setDraft}
                onSubmit={handleSubmit}
                disabled={isQuerying}
                compact
                crossCameraMode={crossCameraMode}
                onToggleCrossCamera={() => setCrossCameraMode((prev) => !prev)}
                eventType={eventType}
                onEventTypeChange={setEventType}
                cameraScopeLabel={cameraScopeLabel}
              />
            </div>
          </div>
        </>
      )}

      {/* Quiet bottom footer mirroring reference screenshot */}
      <footer className="flex h-10 shrink-0 items-center justify-between border-t border-[#F4F3F8] px-4 text-[11px] text-[#8B8BA2] sm:px-6">
        <span className="hidden sm:inline">
          Pre-recorded video archive only · No live camera feeds
        </span>
        <span className="mx-auto sm:mx-0">
          {settings.useMockData ? (
            <>
              Showing sample demo data ·{' '}
              <button
                type="button"
                onClick={() => navigate('/settings')}
                className="font-medium text-lavender-600 hover:underline"
              >
                Configure FastAPI backend
              </button>
            </>
          ) : (
            <span>Connected to FastAPI backend ({settings.apiBaseUrl})</span>
          )}
        </span>
        <button
          type="button"
          onClick={() => setHelpOpen(true)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-[#E8E7F0] text-[#7A7A93] transition-colors hover:bg-lavender-50 hover:text-lavender-700"
          aria-label="Investigation workflow help"
        >
          <HelpCircle className="h-3.5 w-3.5" />
        </button>
      </footer>

      <Dialog open={helpOpen} onOpenChange={setHelpOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>How T.R.A.C.E.R. Works</DialogTitle>
            <DialogDescription>
              Temporal Retrieval and Analysis of CCTV Evidence for Investigation & Reasoning
              operates strictly on uploaded, pre-recorded video files.
            </DialogDescription>
          </DialogHeader>
          <ol className="space-y-2.5 text-[13px] text-[#35354A]">
            <li className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-lavender-100 text-xs font-semibold text-lavender-700">
                1
              </span>
              <span>
                <strong>Upload Recorded Videos</strong> — Add MP4, AVI, or MOV exports with camera
                and location metadata.
              </span>
            </li>
            <li className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-lavender-100 text-xs font-semibold text-lavender-700">
                2
              </span>
              <span>
                <strong>Process &amp; Index</strong> — Track indexing status (Uploaded, Processing,
                Completed, Failed) in the Video Library.
              </span>
            </li>
            <li className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-lavender-100 text-xs font-semibold text-lavender-700">
                3
              </span>
              <span>
                <strong>Ask Questions</strong> — Describe people, objects, vehicles, or time-based
                events in plain English.
              </span>
            </li>
            <li className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-lavender-100 text-xs font-semibold text-lavender-700">
                4
              </span>
              <span>
                <strong>Retrieve Matching Evidence</strong> — Review evidence-grounded cards with
                camera IDs, source videos, and timestamps (no fabricated scores).
              </span>
            </li>
            <li className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-lavender-100 text-xs font-semibold text-lavender-700">
                5
              </span>
              <span>
                <strong>View Video Clips &amp; Timestamps</strong> — Jump directly to the relevant
                moment in the player.
              </span>
            </li>
          </ol>
        </DialogContent>
      </Dialog>
    </div>
  )
}
