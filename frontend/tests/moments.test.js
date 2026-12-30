import test from 'node:test'
import assert from 'node:assert/strict'
import { groupMoments, playMoment } from '../src/lib/moments.js'

const videos = ['one', 'two'].map((video_id) => ({
  video_id,
  status: 'Completed',
  session_id: 'current',
}))
const entry = { video_id: 'one', session_id: 'current', event_type: 'entry', timestamp_sec: 5 }

test('timestamps are unique and chronological within each video and event', () => {
  const groups = groupMoments(
    [
      entry,
      entry,
      { ...entry, timestamp_sec: 0 },
      { ...entry, timestamp_sec: 5.4 },
      { ...entry, video_id: 'two' },
      { ...entry, event_type: 'exit' },
    ],
    videos,
  )
  assert.deepEqual(
    groups.map((g) => g.times),
    [[0, 5, 5.4], [5], [5]],
  )
  assert.equal(groups[1].source.video_id, 'two')
})

test('missing offsets and obsolete sessions do not point to the beginning of another recording', () => {
  const [missing, stale, deleted] = groupMoments(
    [
      { ...entry, timestamp_sec: null },
      { ...entry, session_id: 'old' },
      { ...entry, video_id: 'deleted' },
    ],
    videos,
  )
  assert.deepEqual(missing.times, [])
  assert.equal(stale.source, undefined)
  assert.equal(deleted.source, undefined)
})

test('a repeated click restarts playback at the exact offset, including zero', () => {
  const jumps = []
  const player = {
    duration: 30,
    play() {
      jumps.push(this.currentTime)
      return Promise.resolve()
    },
  }
  for (const seconds of [21.55, 5, 5, 0]) assert.equal(playMoment(player, seconds), true)
  for (const invalid of [-1, NaN, Infinity, null, 30])
    assert.equal(playMoment(player, invalid), false)
  assert.deepEqual(jumps, [21.55, 5, 5, 0])
})
