import test from 'node:test'
import assert from 'node:assert/strict'
import {
  compareSnapshots, csv, filterClients, filterConnections, filtersFrom, groupQuery, snapshot, summarize,
} from '../src/lib/explorer.js'

const first = {
  id: 'a', ip: '2001:db8::a', domain: 'example.test', inbound: 'vless/main', outbound: 'edge',
  protocol: 'tcp/tls', ru: 5, rd: 100, started: 1000, up: 20, down: 300, rule: 'route(edge)',
}
const second = { ...first, id: 'b', ip: '2001:db8::aa', domain: 'cdn.example.test', ru: 0, rd: 0 }
const batch = snapshot({ at: 5000, rows: [first, second] })

test('snapshots capture elapsed time and totals once independent of later filtering', () => {
  assert.equal(batch.rows[0].age, 4)
  assert.equal(batch.rows[0].rate, 105)
  assert.equal(batch.rows[0].total, 320)
  assert.deepEqual(summarize(batch.rows), { ips: 2, ru: 5, rd: 100, bytes: 640, online: 0 })
  assert.equal(snapshot({ at: 999, rows: [first] }).rows[0].age, 0)
  assert.equal(snapshot({ at: 999, rows: [{ ...first, started: null }] }).rows[0].age, null)
})

test('combine exact fields, rule search, transfer and inclusive volume predicates', () => {
  const run = query => filterConnections(batch.rows, filtersFrom(query, true)).map(r => r.id)
  assert.deepEqual(run({ ...groupQuery(first), outbound: 'edge', q: 'Route', min_bytes: 320 }), ['a'])
  assert.deepEqual(run({ q: 'example.test' }), ['a', 'b'])
  assert.deepEqual(run({ ip: first.ip }), ['a'])
  assert.deepEqual(run({ domain: 'EXAMPLE.TEST.' }), ['a'])
  assert.deepEqual(run({ transferring: '1' }), ['a'])
  assert.deepEqual(run({ min_bytes: 321 }), [])
  assert.deepEqual(run({ protocol: 'tcp' }), [])
  assert.deepEqual(run({ outbound: 'other' }), [])
})

test('route parameters cannot inject unrelated server options or invalid ranges', () => {
  const f = filtersFrom({ sort: 'other', limit: 50000, q: '*'.repeat(150), min_bytes: -1, since: 'forever', transferring: '1' })
  assert.equal(f.since, 'all')
  assert.equal(f.min_bytes, 0)
  assert.equal(f.q.length, 100)
  assert.ok(!('sort' in f) && !('limit' in f) && !('transferring' in f))
})

test('snapshot comparison checks reused IDs and does not mislabel rate changes', () => {
  const moving = snapshot({ at: 6000, rows: [{ ...second, rd: 1 }] })
  const result = compareSnapshots(batch, moving, filtersFrom({ transferring: true }, true))
  assert.equal(result.added.size, 0)
  assert.deepEqual(result.gone.map(r => r.id), ['a'])
  const reused = snapshot({ at: 7000, rows: [{ ...first, started: 6000 }] })
  const delta = compareSnapshots(batch, reused, filtersFrom({}, true))
  assert.deepEqual([...delta.added], ['a'])
  assert.deepEqual(delta.gone.map(r => r.id), ['a', 'b'])
})

test('client status combines with IP, ASN or operator search', () => {
  const records = [{ ...first, online: 1, asn: 64511 }, { ...second, banned: true, online: 0, isp: 'Example ISP' }]
  assert.equal(filterClients(records, 'as64511', 'online').length, 1)
  assert.equal(filterClients(records, 'ISP', 'online').length, 0)
  assert.equal(filterClients(records, 'ISP', 'banned').length, 1)
  assert.equal(filterClients(records, '', 'offline').length, 1)
})

test('CSV only exports whitelisted data with literal formula cells and quotes', () => {
  const row = { ...first, id: 'sensitive-id', destination: 'sensitive-ip', rule: 'sensitive-rule', ban_reason: 'sensitive-reason', domain: '  =x("y")', location: '@test' }
  const live = csv('live', [row], 5000)
  const clients = csv('ips', [row], 5000)
  assert.ok(live.startsWith('\ufeffip,domain,protocol,'))
  assert.ok(live.includes(`"'  =x(""y"")"`))
  assert.ok(clients.includes(`"'@test"`))
  assert.ok(live.endsWith('"5000"\r\n'))
  assert.doesNotMatch(live + clients, /sensitive/)
})
