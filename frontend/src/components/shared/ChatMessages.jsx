import React from 'react'
import { Moments } from './Moment'
import { Aperture } from './Aperture'

export function ChatMessages({ chat, videos, videoId, latest, selection, jump, loading }) {
  const lastIndex = chat.messages.length - 1
  return (
    <>
      {chat.messages.map((m, n) =>
        m.role === 'user' ? (
          <p
            key={n}
            ref={n === lastIndex ? latest : null}
            className="question ml-auto max-w-[85%] w-fit bg-[#f2effc] px-5 py-3 rounded-2xl whitespace-pre-wrap break-words"
          >
            {m.content}
          </p>
        ) : (
          <div key={n} className="reply" ref={n === lastIndex ? latest : null}>
            <div className="answer-text flex items-start gap-3">
              <Aperture size={26} />
              <p>{m.content}</p>
            </div>
            <Moments
              results={m.results}
              videos={videos}
              showTitle={!videoId}
              selection={selection}
              onJump={jump}
            />
          </div>
        ),
      )}
      {loading && (
        <div role="status" className="searching">
          <span aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
            <i />
          </span>
          {videoId ? 'Checking this video…' : 'Searching videos…'}
        </div>
      )}
    </>
  )
}
