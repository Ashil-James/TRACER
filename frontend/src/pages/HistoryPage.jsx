import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { History, MessageCircle, Search, SquarePen } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Library, RowActions, WelcomePage } from '@/components/shared/Library'
import { useTracer } from '@/context/TracerContext'
import { formatShortDate } from '@/lib/utils'

export function HistoryPage() {
  const { investigations, setHistory, cameras } = useTracer()
  function source(chat) {
    if (chat.video_title) return chat.video_title
    if (!chat.camera_scope || chat.camera_scope === 'all') return 'All videos'
    return cameras.find((c) => c.camera_id === chat.camera_scope)?.name || 'Selected camera'
  }
  const [q, setQ] = useState('')
  const query = q.trim().toLowerCase()
  const items = investigations.filter((i) =>
    [i.title, source(i), ...i.messages.map((m) => m.content)]
      .join(' ')
      .toLowerCase()
      .includes(query),
  )
  if (!investigations.length)
    return (
      <WelcomePage
        icon={History}
        heading={
          <>
            No chats <em>yet</em>
          </>
        }
      >
        <Button asChild>
          <Link to="/">
            <SquarePen />
            New investigation
          </Link>
        </Button>
      </WelcomePage>
    )
  const tools = (
    <label className="history-search">
      <Search size={16} />
      <input
        type="search"
        aria-label="Search history"
        placeholder="Search chats or videos"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
    </label>
  )
  return (
    <Library
      heading={
        <>
          Chat <em>history</em>
        </>
      }
      tools={tools}
    >
      {!items.length && (
        <p className="no-results" role="status">
          No matching chats. <button onClick={() => setQ('')}>Clear search</button>
        </p>
      )}
      {items.map((i) => (
        <article className="row history-row" key={i.id}>
          <Link className="library-entry" to={'/?chat=' + i.id} title={i.title}>
            <span className="history-mark">
              <MessageCircle size={18} />
            </span>
            <div className="entry-copy">
              <h2>{i.title}</h2>
              <p>{source(i)}</p>
            </div>
            <time dateTime={i.updated_at}>{formatShortDate(i.updated_at)}</time>
          </Link>
          <RowActions
            title={i.title}
            onRename={(title) =>
              setHistory((prev) =>
                prev.map((item) => (item.id === i.id ? { ...item, title } : item)),
              )
            }
            onDelete={() => setHistory((prev) => prev.filter((item) => item.id !== i.id))}
          />
        </article>
      ))}
    </Library>
  )
}
