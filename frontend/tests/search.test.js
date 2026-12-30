import test from 'node:test'
import assert from 'node:assert/strict'
import { matchEvents } from '../src/lib/search.js'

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
