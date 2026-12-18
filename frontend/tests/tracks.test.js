import test from 'node:test'
import assert from 'node:assert/strict'
import { boxAt, labelPosition, trackSummary } from '../src/lib/tracks.js'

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
