import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { MoreHorizontal, MessageSquare } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useTracer } from '@/context/TracerContext'
import { formatDateTime } from '@/lib/utils'
export function HistoryPage() {
  const { investigations, setHistory } = useTracer()
  const [q, setQ] = useState('')
  const items = investigations.filter((i) =>
    [i.title, ...i.messages.map((m) => m.content)]
      .join(' ')
      .toLowerCase()
      .includes(q.trim().toLowerCase()),
  )
  function rename(i) {
    const title = prompt('Investigation name', i.title)?.trim()
    if (title)
      setHistory((prev) => prev.map((item) => (item.id === i.id ? { ...item, title } : item)))
  }
  function remove(i) {
    if (!confirm('Delete “' + i.title + '” from history?')) return
    setHistory((prev) => prev.filter((item) => item.id !== i.id))
  }
  return (
    <div className="page">
      <div className="wrap library">
        <h1>History</h1>
        {!!investigations.length && (
          <input
            type="search"
            aria-label="Search history"
            placeholder="Search history"
            className="mb-5"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        )}
        {!items.length && (
          <p className="empty blank">
            <MessageSquare size={26} />
            {investigations.length ? 'No matching investigations.' : 'No investigations yet.'}
          </p>
        )}
        {items.map((i) => (
          <div className="row" key={i.id}>
            <span className="history-mark">
              <MessageSquare size={18} />
            </span>
            <Link className="flex-1 min-w-0" to={'/?chat=' + i.id}>
              <h2 className="truncate font-semibold">{i.title}</h2>
              <p className="text-muted-foreground truncate">
                {i.video_title
                  ? i.video_title + ' · ' + formatDateTime(i.updated_at)
                  : formatDateTime(i.updated_at)}
              </p>
            </Link>
            <DropdownMenu>
              <DropdownMenuTrigger className="icon" aria-label={'Options for ' + i.title}>
                <MoreHorizontal size={18} />
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => rename(i)}>Rename</DropdownMenuItem>
                <DropdownMenuItem onSelect={() => remove(i)}>Delete</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        ))}
      </div>
    </div>
  )
}
