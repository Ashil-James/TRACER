import test from 'node:test'
import assert from 'node:assert/strict'
import { boxAt, labelPosition, trackSummary, withDisplayNumbers } from '../src/lib/tracks.js'

test('track labels separate people and other objects', () => {
  assert.equal(trackSummary({ person: 2, car: 1, backpack: 2 }), '2 people · 3 other objects')
  assert.equal(trackSummary({ person: 1, bottle: 1 }), '1 person · 1 other object')
  assert.equal(trackSummary({}), '0 people · 0 other objects')
})

test('overlay interpolates regular samples without bridging a long gap', () => {
  const samples = [[1, 10, 5, 50, 100], [1.5, 20, 5, 60, 100], [4, 80, 5, 90, 50]]
  assert.equal(boxAt(samples, 0), null)
  assert.deepEqual(boxAt(samples, 1.25), [15, 5, 55, 100])
  assert.deepEqual(boxAt(samples, 1.5), [20, 5, 60, 100])
  assert.equal(boxAt(samples, 2), null)
  assert.deepEqual(boxAt(samples, 4), [80, 5, 90, 50])
  assert.equal(boxAt(samples, 5), null)
})

test('IDs remain separated and in frame when people overlap', () => {
  const first = labelPosition([230, 465, 340, 920], 200, 40, 576, 1024, [])
  const second = labelPosition([190, 460, 254, 822], 200, 40, 576, 1024, [first])
  assert.ok(second.y + 40 <= first.y)
  const atEdge = labelPosition([490, 10, 575, 240], 200, 40, 576, 1024, [])
  assert.equal(atEdge.x, 376)
  assert.equal(atEdge.y, 240)
})


test('each class starts at one and retains unique internal IDs regardless of input order', () => {
  const tracks = [
    [16, 'motorcycle', 5], [15, 'car', 4], [13, 'car', 4],
    [14, 'motorcycle', 3], [1, 'person', 1], [17, 'backpack', 7],
  ].map(([local_track_id, class_name, first_seen_sec]) => ({ local_track_id, class_name, first_seen_sec }))
  const numbered = withDisplayNumbers(tracks)
  assert.deepEqual(numbered.map(t => [t.local_track_id, t.display_number]),
    [[1, 1], [14, 1], [13, 1], [15, 2], [16, 2], [17, 1]])
  assert.deepEqual(withDisplayNumbers([...tracks].reverse()), numbered)
  assert.equal(withDisplayNumbers([tracks[0]])[0].display_number, 1)
  assert.equal(tracks[0].local_track_id, 16)
  assert.equal(tracks[0].display_number, undefined)
})
