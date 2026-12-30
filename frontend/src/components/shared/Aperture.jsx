import React from 'react'

export function Aperture({ size = 34 }) {
  const id = React.useId().replaceAll(':', '')
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 80 80" fill="none">
      <defs>
        <linearGradient id={id} x1="0" x2="1" y1="0" y2=".6">
          <stop stopColor="#B49AFF" />
          <stop offset=".55" stopColor="#8662F0" />
          <stop offset="1" stopColor="#6136CC" />
        </linearGradient>
      </defs>
      {Array.from({ length: 6 }, (_, i) => (
        <path
          key={i}
          transform={'rotate(' + 60 * i + ' 40 40)'}
          d="M 6.8 24.2 A 36.8 36.8 0 0 1 33.9 3.7 L 45.9 24.2 Z"
          fill={'url(#' + id + ')'}
        />
      ))}
    </svg>
  )
}
