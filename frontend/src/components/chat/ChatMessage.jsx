import React from 'react'
import { AlertCircle, SearchX } from 'lucide-react'
import { TracerMark } from '@/components/shared/TracerLogo'
import { EvidenceCard } from '@/components/chat/EvidenceCard'
import { formatTimeOnly } from '@/lib/utils'

function renderInlineCode(text) {
  if (!text) return null
  const parts = String(text).split(/(`[^`]+`)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={idx}
          className="rounded-md bg-[#F3F2F9] px-1.5 py-0.5 font-mono text-[12px] text-[#353058]"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>
  })
}

export function ChatMessage({ message, evidenceById }) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end animate-fade-up">
        <div className="max-w-[82%] rounded-2xl rounded-tr-md bg-gradient-to-br from-[#F0ECFD] to-[#E9EDFD] px-4 py-3 text-[13.5px] leading-relaxed text-[#1E1C33] ring-1 ring-lavender-200/70 sm:max-w-[70%]">
          <p>{message.content}</p>
          <p className="mt-1 text-right text-[10px] text-[#7D789B]">
            {formatTimeOnly(message.created_at)}
          </p>
        </div>
      </div>
    )
  }

  const matchedEvidence = (message.evidence_ids || [])
    .map((id) => evidenceById.get(id))
    .filter(Boolean)

  return (
    <div className="flex items-start gap-3 animate-fade-up">
      <TracerMark size="sm" className="mt-0.5" />
      <div className="min-w-0 flex-1 space-y-3">
        <div className="flex items-center gap-2">
          <span className="text-[12.5px] font-semibold text-[#1E1E2C]">T.R.A.C.E.R.</span>
          <span className="text-[11px] text-muted-foreground">
            {formatTimeOnly(message.created_at)}
          </span>
        </div>

        {message.status === 'error' ? (
          <div className="flex items-start gap-2.5 rounded-2xl border border-rose-200 bg-rose-50/70 px-4 py-3 text-[13px] text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <p>{message.content}</p>
          </div>
        ) : message.status === 'no_match' ? (
          <div className="flex items-start gap-2.5 rounded-2xl border border-[#EAE9F2] bg-[#FAFAFD] px-4 py-3 text-[13px] leading-relaxed text-[#484860]">
            <SearchX className="mt-0.5 h-4 w-4 shrink-0 text-lavender-500" />
            <p>{message.content}</p>
          </div>
        ) : (
          <p className="text-[13.5px] leading-relaxed text-[#2C2C3F]">
            {renderInlineCode(message.content)}
          </p>
        )}

        {matchedEvidence.length > 0 && (
          <div className="grid grid-cols-1 gap-3.5 pt-1 sm:grid-cols-2">
            {matchedEvidence.map((item) => (
              <EvidenceCard key={item.event_id} evidence={item} compact />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export function ChatLoadingMessage() {
  return (
    <div className="flex items-start gap-3 animate-fade-up">
      <TracerMark size="sm" className="mt-0.5" />
      <div className="min-w-0 flex-1 space-y-2.5">
        <div className="flex items-center gap-2">
          <span className="text-[12.5px] font-semibold text-[#1E1E2C]">T.R.A.C.E.R.</span>
          <span className="text-[11px] text-lavender-600 animate-pulse-soft">
            Searching indexed recordings…
          </span>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {[0, 1].map((idx) => (
            <div
              key={idx}
              className="overflow-hidden rounded-2xl border border-[#EAE9F2] bg-white p-3"
            >
              <div className="aspect-video w-full animate-pulse rounded-xl bg-[#F2F1F8]" />
              <div className="mt-3 h-3 w-4/5 animate-pulse rounded bg-[#F2F1F8]" />
              <div className="mt-2 h-3 w-1/2 animate-pulse rounded bg-[#F2F1F8]" />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
