import assert from 'node:assert/strict'
import test from 'node:test'
import { availableRoutes, matchingCommands } from '../src/lib/navigation.js'
import { createTransport } from '../src/lib/transport.js'

test('route visibility and the command palette respect capabilities', () => {
  const routes = availableRoutes('singbox')
  assert.equal(routes[0].name, 'overview')
  assert.equal(routes.some(r => ['rules', 'manage', 'xray'].includes(r.name)), false)
  assert.deepEqual(matchingCommands(routes, '流量 预算').map(r => r.name), ['insights'])
  assert.equal(matchingCommands(routes, 'P95')[0].name, 'reliability')
  const xray = availableRoutes('xray', { management: true, client_rules: true, xray_bans: true }, true)
  const view = name => xray.find(r => r.name === name).view
  for (const key of ['rules', 'manage', 'host', 'insights', 'reliability', 'bans']) assert.equal(view(key), key)
  assert.equal(view('live'), 'xrayMain')
  assert.equal(xray.find(r => r.name === 'clients').title, '在线节点')
})

const frame = t => ({ t, up: 2, down: 1, out: {} })
function start() {
  let tick, time = 0
  const requests = [], sources = [], state = {}
  const stop = createTransport({
    state, now: () => time, hidden: () => false,
    read: () => new Promise(resolve => requests.push(t => resolve({ series: [frame(1)], frame: frame(t) }))),
    connect: () => {
      const source = { close() { this.closed = true }, addEventListener(_, callback) { this.frame = callback } }
      sources.push(source)
      return source
    },
    clock: { setInterval(fn) { tick = fn }, clearInterval() { tick = null } },
  })
  return { requests, sources, state, stop, advance(t) { time = t; tick() } }
}
test('a slow seed cannot replace a newer frame, a stopped transport ignores late events', async () => {
  const { requests, sources, state, stop } = start()
  sources[0].frame({ data: JSON.stringify(frame(3000)) })
  requests[0](1000)
  await Promise.resolve()
  assert.deepEqual(state.samples.map(s => s.t), [1, 3000])
  assert.equal(state.frame.t, 3000)
  stop()
  sources[0].frame({ data: JSON.stringify(frame(5000)) })
  assert.equal(state.frame.t, 3000)
})
test('buffered streams switch to single-flight polling and automatically recover', async () => {
  const { requests, sources, state, stop, advance } = start()
  requests[0](1000)
  await Promise.resolve()
  sources[0].frame({ data: 'broken' })
  advance(8000)
  assert.equal(sources[0].closed, true)
  advance(11000)
  assert.equal(requests.length, 2)
  requests[1](11000)
  await Promise.resolve()
  assert.equal(state.link, 'polling')
  advance(39000)
  sources[1].frame({ data: JSON.stringify(frame(39000)) })
  requests[2](38000)
  await Promise.resolve()
  assert.equal(state.link, 'stream')
  assert.equal(state.frame.t, 39000)
  stop()
})
test('late HTTP result after engine switch cannot seed a new dashboard', async () => {
  const { requests, state, stop } = start()
  stop()
  requests[0](1000)
  await Promise.resolve()
  assert.equal(state.frame, null)
  assert.deepEqual(state.samples, [])
})
test('duplicate frames do not mask an outage and old samples expire by time', async () => {
  const { requests, sources, state, stop, advance } = start()
  requests[0](1000)
  await Promise.resolve()
  const emit = t => sources[0].frame({ data: JSON.stringify(frame(t)) })
  emit(2000)
  advance(6000)
  emit(2000)
  advance(9000)
  assert.equal(state.link, 'offline')
  requests[1](undefined)
  await Promise.resolve()
  assert.equal(state.link, 'offline')
  advance(12000)
  requests[2](305000)
  await Promise.resolve()
  assert.deepEqual(state.samples.map(s => s.t), [305000])
  stop()
})
