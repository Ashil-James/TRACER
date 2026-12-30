import React from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { TooltipProvider } from '@/components/ui/tooltip'
import { Toaster } from '@/components/ui/sonner'
import { TracerProvider } from '@/context/TracerContext'
import { AppShell } from '@/components/layout/AppShell'
import { InvestigationChatPage } from '@/pages/InvestigationChatPage'
import { HistoryPage } from '@/pages/HistoryPage'
import { VideoUploadPage } from '@/pages/VideoUploadPage'
import { VideoLibraryPage } from '@/pages/VideoLibraryPage'
import { VideoPlayerPage } from '@/pages/VideoPlayerPage'

export default function App() {
  return (
    <TracerProvider>
      <TooltipProvider delayDuration={250}>
        <AppShell>
          <Routes>
            <Route path="/" element={<InvestigationChatPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/upload" element={<VideoUploadPage />} />
            <Route path="/videos" element={<VideoLibraryPage />} />
            <Route path="/videos/:videoId" element={<VideoPlayerPage />} />
            <Route path="/evidence/:eventId" element={<VideoPlayerPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AppShell>
        <Toaster />
      </TooltipProvider>
    </TracerProvider>
  )
}
