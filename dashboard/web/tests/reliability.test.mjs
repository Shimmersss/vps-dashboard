import assert from 'node:assert/strict'
import test from 'node:test'
import { compareRound, incidentsInPeriod, matrix, selection, successRate } from '../src/lib/reliability.js'

const observation = (target, status, last_at = 10) => ({ target, last_at, status, samples: 1, failures: Number(status === 'failed') })
const { lines, targets } = matrix([
  { instance: 'A', tag: 'out', cells: [observation('trace', 'ok'), observation('Video', 'archived')] },
  { instance: 'B', tag: 'out', cells: [observation('trace', 'failed'), observation('Video', 'ok'), observation('Old', 'stale')] },
  { instance: 'C', tag: 'out', cells: [observation('trace', 'ok', 9)] },
  { instance: 'D', tag: 'out', cells: [observation('Other', 'ok')] },
])

test('missing samples and tiny failure rates never imply 100% availability', () => {
  assert.equal(successRate(0, 0), '—')
  assert.equal(successRate(1, 1), '0%')
  assert.equal(successRate(3, 1), '66.67%')
  assert.equal(successRate(50000, 1), '>99.99%')
  assert.equal(successRate(50000, 49999), '<0.01%')
  assert.equal(successRate(50000, 0), '100%')
})

test('matrix preserves target order, isolates tags and prioritizes a failing cell', () => {
  assert.deepEqual(targets, ['trace', 'Video', 'Old', 'Other'])
  assert.notEqual(lines[0].cells.get('trace').key, lines[1].cells.get('trace').key)
  assert.equal(selection(lines, '').line.instance, 'B')
  assert.equal(selection(lines, lines[0].cells.get('trace').key).line.instance, 'A')
  assert.equal(selection([], ''), undefined)
})

test('cohort comparison excludes missing, obsolete and differently timed samples', () => {
  assert.equal(compareRound(lines, selection(lines, '')), '同轮探测中，此目标在 1 / 2 个出口失败，此出口有 1 / 2 个目标失败。')
  assert.equal(compareRound(lines, selection(lines, lines[0].cells.get('Video').key)), '')
})

test('time selection keeps incident boundaries consistent with the ledger window', () => {
  const incidents = [{ start: 98, last: 100 }, { start: 105, last: 115 }, { start: 110, last: 110 }]
  const cell = { incidents, bins: [[2, 2], [3, 1], [4, 0]] }
  assert.deepEqual(incidentsInPeriod(cell, 0, 100, 10), incidents.slice(1))
  assert.deepEqual(incidentsInPeriod(cell, 1, 100, 10), incidents.slice(1, 2))
  assert.deepEqual(incidentsInPeriod(cell, 2, 100, 10), [])
  assert.equal(incidentsInPeriod(cell, null, 100, 10), incidents)
})
