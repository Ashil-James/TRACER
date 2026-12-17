import React, { useState } from 'react'
import { toast } from 'sonner'
import { CheckCircle2, Loader2, RefreshCw, Server, XCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Badge } from '@/components/ui/badge'
import { useTracer } from '@/context/TracerContext'
import { checkBackendHealth } from '@/services/settingsService'
import { ENDPOINTS } from '@/services/endpoints'

const ENDPOINT_DOCS = [
  { method: 'GET', path: ENDPOINTS.health, purpose: 'Backend & PostgreSQL health probe' },
  { method: 'GET', path: ENDPOINTS.cameras, purpose: 'List configured cameras & zone definitions' },
  { method: 'POST', path: ENDPOINTS.videoUpload, purpose: 'Upload MP4 video + start processing job' },
  { method: 'GET', path: ENDPOINTS.videos, purpose: 'List uploaded recordings & job statuses' },
  { method: 'GET', path: '/videos/:videoId/status', purpose: 'Poll job progress & frame/event metrics' },
  { method: 'GET', path: '/videos/:videoId', purpose: 'Retrieve video metadata & camera details' },
  { method: 'DELETE', path: '/videos/:videoId', purpose: 'Delete uploaded recording & media files' },
  { method: 'GET', path: ENDPOINTS.events, purpose: 'Query detected PostgreSQL events & media URLs' },
]

export function SettingsPage() {
  const { settings, cameras, updateSettings, resetDemoData } = useTracer()
  const [testing, setTesting] = useState(false)
  const [healthResult, setHealthResult] = useState(null)

  const handleTestConnection = async () => {
    setTesting(true)
    setHealthResult(null)
    try {
      await checkBackendHealth(settings.apiBaseUrl)
      setHealthResult({ ok: true, message: 'FastAPI backend responded successfully.' })
      toast.success('Backend health check succeeded.')
    } catch (err) {
      setHealthResult({
        ok: false,
        message: err.message || 'Unable to reach backend. Keep Demo Mode enabled until FastAPI is running.',
      })
    } finally {
      setTesting(false)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-y-auto bg-white thin-scroll">
      <div className="mx-auto w-full max-w-4xl px-4 py-6 sm:px-8 sm:py-8">
        <div className="mb-6 border-b border-[#F1F0F6] pb-5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-lavender-600">
            Workspace &amp; Integration
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] text-[#151522]">
            Settings
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Configure your workspace preferences and future FastAPI backend connection.
          </p>
        </div>

        <div className="space-y-5">
          {/* Profile & Display Preferences */}
          <Card className="border-[#EAE9F2] shadow-xs">
            <CardHeader>
              <CardTitle className="text-[15px]">Investigator Profile &amp; Display</CardTitle>
              <CardDescription className="text-xs">
                Customize how T.R.A.C.E.R. presents evidence and default search scope.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="investigator-name">Display name</Label>
                  <Input
                    id="investigator-name"
                    value={settings.investigatorName}
                    onChange={(e) => updateSettings({ investigatorName: e.target.value })}
                    placeholder="Investigator"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="default-scope">Default camera scope</Label>
                  <Select
                    value={settings.defaultCameraScope}
                    onValueChange={(value) => updateSettings({ defaultCameraScope: value })}
                  >
                    <SelectTrigger id="default-scope">
                      <SelectValue placeholder="Select scope" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">All Indexed Videos</SelectItem>
                      {cameras.slice(0, 4).map((cam) => (
                        <SelectItem key={cam.camera_id} value={cam.camera_id}>
                          {cam.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="flex items-center justify-between gap-4 border-t border-[#F2F1F7] pt-4">
                <div>
                  <p className="text-[13px] font-medium text-[#1D1D2D]">
                    Show confidence scores when provided
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Scores are hidden automatically whenever the backend omits them.
                  </p>
                </div>
                <Switch
                  checked={settings.showConfidenceScores}
                  onCheckedChange={(checked) => updateSettings({ showConfidenceScores: checked })}
                />
              </div>

              <div className="flex items-center justify-between gap-4 border-t border-[#F2F1F7] pt-4">
                <div>
                  <p className="text-[13px] font-medium text-[#1D1D2D]">
                    Show Demo Mode badge in chat header
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Clearly indicates when responses come from mock demonstration records.
                  </p>
                </div>
                <Switch
                  checked={settings.showDemoBadge}
                  onCheckedChange={(checked) => updateSettings({ showDemoBadge: checked })}
                />
              </div>
            </CardContent>
          </Card>

          {/* FastAPI Backend Integration */}
          <Card className="border-[#EAE9F2] shadow-xs">
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-[15px]">
                    <Server className="h-4 w-4 text-lavender-500" />
                    FastAPI Backend Connection
                  </CardTitle>
                  <CardDescription className="mt-1 text-xs">
                    API routes are centralized in{' '}
                    <code className="rounded bg-[#F3F2F8] px-1.5 py-0.5 font-mono text-[11px]">
                      src/services/endpoints.js
                    </code>{' '}
                    for easy swap-in once backend contracts are finalized.
                  </CardDescription>
                </div>
                <Badge variant={settings.useMockData ? 'secondary' : 'success'}>
                  {settings.useMockData ? 'Mock Demo Mode' : 'Live API Mode'}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between gap-4 rounded-xl border border-[#EFEFF5] bg-[#FAFAFD] p-3.5">
                <div>
                  <p className="text-[13px] font-medium text-[#1D1D2D]">
                    Use separated mock data
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Keep enabled during frontend demos when FastAPI is not running locally.
                  </p>
                </div>
                <Switch
                  checked={settings.useMockData}
                  onCheckedChange={(checked) => updateSettings({ useMockData: checked })}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="api-base-url">API Base URL (Axios)</Label>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input
                    id="api-base-url"
                    value={settings.apiBaseUrl}
                    onChange={(e) => updateSettings({ apiBaseUrl: e.target.value })}
                    placeholder="http://localhost:8000/api"
                    className="font-mono text-xs"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleTestConnection}
                    disabled={testing}
                    className="shrink-0"
                  >
                    {testing ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Testing…
                      </>
                    ) : (
                      'Test Connection'
                    )}
                  </Button>
                </div>
              </div>

              {healthResult && (
                <div
                  className={`flex items-start gap-2 rounded-xl border px-3.5 py-2.5 text-xs ${
                    healthResult.ok
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                      : 'border-amber-200 bg-amber-50 text-amber-800'
                  }`}
                >
                  {healthResult.ok ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                  ) : (
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  )}
                  <span>{healthResult.message}</span>
                </div>
              )}

              {/* Proposed endpoints table */}
              <div className="mt-4 overflow-hidden rounded-xl border border-[#EFEFF5]">
                <div className="border-b border-[#EFEFF5] bg-[#FAFAFD] px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Proposed Endpoints (Not Finalized)
                </div>
                <div className="divide-y divide-[#F3F2F8]">
                  {ENDPOINT_DOCS.map((item) => (
                    <div
                      key={`${item.method}-${item.path}`}
                      className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2 text-xs"
                    >
                      <div className="flex items-center gap-2.5">
                        <span className="w-14 rounded-md bg-lavender-50 px-1.5 py-0.5 text-center font-mono text-[10px] font-semibold text-lavender-700">
                          {item.method}
                        </span>
                        <code className="font-mono text-[11.5px] text-[#26263A]">{item.path}</code>
                      </div>
                      <span className="text-muted-foreground">{item.purpose}</span>
                    </div>
                  ))}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Reset Demo Data */}
          <Card className="border-[#EAE9F2] shadow-xs">
            <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
              <div>
                <p className="text-[13.5px] font-semibold text-[#1D1D2D]">Reset demo data</p>
                <p className="text-xs text-muted-foreground">
                  Restore sample investigations, video library items, and mock evidence records.
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  resetDemoData()
                  toast.success('Demo data restored.')
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Reset Demo Data
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
