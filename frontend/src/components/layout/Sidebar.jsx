import React, { useMemo } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  FileVideo,
  FolderSearch,
  History,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  Settings,
  UploadCloud,
  X,
} from 'lucide-react'
import { TracerLogo } from '@/components/shared/TracerLogo'
import { useTracer } from '@/context/TracerContext'
import { cn, getRelativeGroup } from '@/lib/utils'

const NAV_ITEMS = [
  { to: '/', label: 'Investigation Chat', icon: MessageSquareText, end: true },
  { to: '/history', label: 'Search History', icon: History },
  { to: '/upload', label: 'Video Upload', icon: UploadCloud },
  { to: '/videos', label: 'Video Library', icon: FileVideo },
  { to: '/evidence', label: 'Evidence Library', icon: FolderSearch },
  { to: '/settings', label: 'Settings', icon: Settings },
]

const GROUP_ORDER = ['Today', 'Yesterday', '7 days', 'Older']

export function Sidebar({ collapsed, onToggleCollapse, mobileOpen, onCloseMobile }) {
  const navigate = useNavigate()
  const location = useLocation()
  const {
    investigations,
    activeInvestigationId,
    startNewInvestigation,
    selectInvestigation,
    setSearchOpen,
    settings,
  } = useTracer()

  const groupedHistory = useMemo(() => {
    const groups = { Today: [], Yesterday: [], '7 days': [], Older: [] }
    investigations.slice(0, 12).forEach((inv) => {
      const bucket = getRelativeGroup(inv.updated_at || inv.created_at)
      groups[bucket].push(inv)
    })
    return GROUP_ORDER.map((label) => ({ label, items: groups[label] })).filter(
      (g) => g.items.length > 0
    )
  }, [investigations])

  const handleNewInvestigation = () => {
    startNewInvestigation()
    navigate('/')
    onCloseMobile?.()
  }

  const handleOpenInvestigation = (id) => {
    selectInvestigation(id)
    navigate('/')
    onCloseMobile?.()
  }

  const content = (
    <div className="flex h-full flex-col bg-[#F7F7FA] text-[#1E1E2C]">
      {/* Brand header */}
      <div
        className={cn(
          'flex h-16 shrink-0 items-center px-4',
          collapsed ? 'justify-center' : 'justify-between'
        )}
      >
        <button
          type="button"
          onClick={handleNewInvestigation}
          className="flex items-center focus:outline-none"
          title="T.R.A.C.E.R. Home"
        >
          <TracerLogo collapsed={collapsed} />
        </button>

        {!collapsed && (
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden h-7 w-7 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-[#EAE9F2] hover:text-foreground lg:flex"
            aria-label="Collapse sidebar"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )}

        <button
          type="button"
          onClick={onCloseMobile}
          className="flex h-7 w-7 items-center justify-center rounded-lg text-muted-foreground hover:bg-[#EAE9F2] lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {collapsed && (
        <div className="mb-2 hidden justify-center lg:flex">
          <button
            type="button"
            onClick={onToggleCollapse}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-[#EAE9F2] hover:text-foreground"
            aria-label="Expand sidebar"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Primary New Investigation CTA */}
      <div className={cn('shrink-0 px-3', collapsed && 'px-2.5')}>
        <button
          type="button"
          onClick={handleNewInvestigation}
          className={cn(
            'flex w-full items-center justify-center gap-2 rounded-xl bg-[#161621] text-[13px] font-medium text-white shadow-sm transition-all hover:bg-[#262636] active:scale-[0.99]',
            collapsed ? 'h-10 px-0' : 'h-10 px-3.5'
          )}
          title="New Investigation"
        >
          <Plus className="h-4 w-4 shrink-0" />
          {!collapsed && <span>New Investigation</span>}
        </button>
      </div>

      {/* Quick Search Trigger */}
      <div className={cn('mt-3 shrink-0 px-3', collapsed && 'px-2.5')}>
        <button
          type="button"
          onClick={() => setSearchOpen(true)}
          className={cn(
            'flex w-full items-center rounded-xl border border-[#E6E5EE] bg-white text-[13px] text-muted-foreground shadow-[0_1px_2px_rgba(17,17,24,0.03)] transition-colors hover:border-lavender-200 hover:text-foreground',
            collapsed ? 'h-9 justify-center px-0' : 'h-9 justify-between px-3'
          )}
          title="Quick search (⌘K)"
        >
          <span className="flex items-center gap-2">
            <Search className="h-3.5 w-3.5 text-muted-foreground/80" />
            {!collapsed && <span>Search</span>}
          </span>
          {!collapsed && (
            <kbd className="rounded-md border border-[#E8E7F0] bg-[#F6F6FA] px-1.5 py-0.5 font-sans text-[10px] font-medium text-muted-foreground">
              ⌘K
            </kbd>
          )}
        </button>
      </div>

      {/* Main Navigation */}
      <nav className={cn('mt-4 shrink-0 space-y-0.5 px-2.5')} aria-label="Primary navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onCloseMobile}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-2.5 rounded-xl text-[13px] font-medium transition-colors',
                collapsed ? 'h-9 justify-center px-0' : 'h-9 px-3',
                isActive
                  ? 'bg-white text-[#171723] shadow-[0_1px_3px_rgba(17,17,24,0.06)] ring-1 ring-[#EAE9F2]'
                  : 'text-[#525266] hover:bg-[#EFEFF6] hover:text-[#171723]'
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={cn(
                    'h-[16px] w-[16px] shrink-0',
                    isActive ? 'text-lavender-600' : 'text-[#7A7A90]'
                  )}
                />
                {!collapsed && <span className="truncate">{label}</span>}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Grouped Recent Investigations */}
      {!collapsed && (
        <div className="mt-4 flex-1 overflow-y-auto px-3 pb-3 thin-scroll">
          <div className="mb-2 border-t border-[#E8E7F0]" />
          {groupedHistory.length === 0 ? (
            <p className="px-2 py-3 text-xs text-muted-foreground">
              No saved investigations yet.
            </p>
          ) : (
            <div className="space-y-4">
              {groupedHistory.map((group) => (
                <div key={group.label}>
                  <p className="mb-1.5 px-2 text-[11px] font-medium text-[#8C8CA3]">
                    {group.label}
                  </p>
                  <div className="space-y-0.5">
                    {group.items.map((inv) => {
                      const isSelected =
                        location.pathname === '/' && activeInvestigationId === inv.id
                      return (
                        <button
                          key={inv.id}
                          type="button"
                          onClick={() => handleOpenInvestigation(inv.id)}
                          className={cn(
                            'flex w-full items-center rounded-lg px-2 py-1.5 text-left text-[12.5px] transition-colors',
                            isSelected
                              ? 'bg-lavender-100/75 font-medium text-lavender-700'
                              : 'text-[#434357] hover:bg-[#ECEBF3] hover:text-[#171723]'
                          )}
                          title={inv.title}
                        >
                          <span className="truncate">{inv.title}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {collapsed && <div className="flex-1" />}

      {/* Bottom Investigator Card */}
      <div className={cn('shrink-0 border-t border-[#EAE9F2] p-3', collapsed && 'p-2.5')}>
        <button
          type="button"
          onClick={() => {
            navigate('/settings')
            onCloseMobile?.()
          }}
          className={cn(
            'flex w-full items-center rounded-xl border border-[#E8E7F0] bg-white p-2 text-left shadow-[0_1px_2px_rgba(17,17,24,0.03)] transition-colors hover:border-lavender-200',
            collapsed ? 'justify-center p-1.5' : 'gap-2.5'
          )}
          title="Settings & API Configuration"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-lavender-200 to-ice-200 text-xs font-semibold text-lavender-700">
            {(settings.investigatorName || 'IN').slice(0, 2).toUpperCase()}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-[12.5px] font-semibold text-[#1E1E2C]">
                {settings.investigatorName || 'Investigator'}
              </p>
              <p className="truncate text-[11px] text-muted-foreground">
                {settings.useMockData ? 'Demo archive mode' : 'FastAPI connected'}
              </p>
            </div>
          )}
          {!collapsed && <Settings className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />}
        </button>
      </div>
    </div>
  )

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside
        className={cn(
          'hidden h-full shrink-0 border-r border-[#EAE9F2] transition-all duration-200 lg:block',
          collapsed ? 'w-[72px]' : 'w-[258px]'
        )}
      >
        {content}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#171726]/30 backdrop-blur-[2px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-[272px] max-w-[85vw] border-r border-[#EAE9F2] shadow-2xl">
            {content}
          </aside>
        </div>
      )}
    </>
  )
}
