import React, { useState } from 'react'
import { Menu } from 'lucide-react'
import { Sidebar } from '@/components/layout/Sidebar'
import { CommandSearchDialog } from '@/components/layout/CommandSearchDialog'
import { TracerMark } from '@/components/shared/TracerLogo'

export function AppShell({ children }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  return (
    <div className="app-canvas-bg flex h-screen w-full overflow-hidden p-0 lg:p-3">
      <div className="flex h-full w-full overflow-hidden bg-white lg:rounded-[24px] lg:border lg:border-white/90 lg:shadow-shell">
        <Sidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <div className="flex min-w-0 flex-1 flex-col bg-white">
          {/* Mobile top trigger bar */}
          <div className="flex h-12 shrink-0 items-center justify-between border-b border-[#EFEFF5] bg-white px-4 lg:hidden">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="flex h-8 w-8 items-center justify-center rounded-lg text-foreground hover:bg-[#F3F2F8]"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2">
              <TracerMark size="sm" />
              <span className="text-sm font-semibold tracking-[0.04em] text-[#171723]">
                T.R.A.C.E.R.
              </span>
            </div>
            <div className="w-8" />
          </div>

          <main className="relative flex min-h-0 flex-1 flex-col overflow-hidden">
            {children}
          </main>
        </div>
      </div>

      <CommandSearchDialog />
    </div>
  )
}
