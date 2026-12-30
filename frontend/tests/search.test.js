import test from 'node:test'
import assert from 'node:assert/strict'
import { matchEvents, canSearchTracks, trackMatches, answerFor } from '../src/lib/search.js'

const videos = [
  { video_id: 'a', status: 'Completed' },
  { video_id: 'b', status: 'Processing' },
]
const entry = { video_id: 'a', primary_class: 'person', event_type: 'zone_entry', camera_id: 'one' }
const events = [
  entry,
  { ...entry, video_id: null },
  { ...entry, video_id: 'b' },
  { ...entry, is_mock: true },
]

test('only searches processed uploads and excludes sample events', () => {
  assert.deepEqual(matchEvents('show me people entering', events, videos, 'all'), [entry])
})
test('respects camera selection and every search term', () => {
  assert.deepEqual(matchEvents('person', events, videos, 'two'), [])
  assert.deepEqual(matchEvents('person with backpack', events, videos, 'one'), [])
  assert.deepEqual(matchEvents('person', events, videos, 'one'), [entry])
})
test('does not invent results for empty or punctuation queries', () => {
  assert.deepEqual(matchEvents('???', events, videos, 'all'), [])
})

test('scopes questions to one recording and its latest processing run', () => {
  const sources = [
    { ...videos[0], session_id: 'latest' },
    { video_id: 'c', status: 'Completed' },
  ]
  const hits = [entry, { ...entry, video_id: 'c' }, { ...entry, session_id: 'old' }]
  assert.deepEqual(matchEvents('What happened in this video?', hits, sources, 'all', 'a'), [entry])
  assert.deepEqual(matchEvents('people', hits, sources, 'all', 'deleted'), [])
})
test('people count uses tracked appearances, never a count of event rows', () => {
  const video = { ...videos[0], track_counts: { person: 2, car: 1 } }
  const q = 'How many people were detected?'
  assert.equal(canSearchTracks(q, video), true)
  assert.equal(canSearchTracks('How many people entered?', video), false)
  const tracks = ['person', 'car', 'person'].map((class_name, i) => ({
    class_name,
    local_track_id: i,
    first_seen_sec: 10 - i,
  }))
  const answer = answerFor(trackMatches(q, video, tracks), true)
  assert.match(answer.content, /2 people/)
  assert.deepEqual(
    answer.results.map((r) => r.timestamp_sec),
    [8, 10],
  )
  assert.ok(answer.results.every((r) => r.video_id === 'a'))
})
test('reports all results even when the preview is limited and groups repeated person IDs', () => {
  const hits = Array.from({ length: 20 }, (_, i) => ({
    ...entry,
    local_track_id: i % 2,
    timestamp_sec: i,
  }))
  const answer = answerFor(hits)
  assert.match(answer.content, /20 matching events/)
  assert.match(answer.content, /2 people/)
  assert.equal(answer.results.length, 12)
})
