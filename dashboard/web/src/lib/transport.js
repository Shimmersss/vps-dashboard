// A transport instance owns its timers and requests. Never publish a late response
// into a new engine, nor let a delayed history seed overwrite a newer SSE frame.
const KEEP = 300
const valid = f => f && Number.isFinite(f.t) && Number.isFinite(f.up) && Number.isFinite(f.down)
const sample = ({ t, up, down, out }) => ({ t, up, down, out: out || {} })

export function createTransport({ state, read, connect, clock = globalThis, now = Date.now, hidden }) {
  let source, timer, pending = false, stopped = false, polling = false
  let lastEvent = now(), lastValid = now(), retryAt = 0, failures = 0, nextPoll = 0

  function receive(frame) {
    if (!valid(frame) || (state.frame && frame.t <= state.frame.t)) return false
    lastValid = now()
    state.frame = frame
    const last = state.samples.at(-1)
    if (!last || frame.t - last.t >= 500) {
      state.samples.push(sample(frame))
      while (state.samples[0]?.t < frame.t - KEEP * 1000) state.samples.shift()
      if (state.samples.length > KEEP) state.samples.splice(0, state.samples.length - KEEP)
    }
    return true
  }

  async function load(seed = false) {
    if (stopped || pending) return
    pending = true
    try {
      const data = await read(seed ? KEEP : 10)
      if (stopped) return
      if (seed) {
        const cutoff = state.samples[0]?.t ?? Infinity
        const latest = Math.max(state.frame?.t || 0, data.frame?.t || 0)
        const history = (data.series || []).filter(s => valid(s) && s.t >= latest - KEEP * 1000 && s.t <= Math.min(cutoff - 500, latest)).map(sample)
        state.samples = history.concat(state.samples).slice(-KEEP)
      }
      const accepted = receive(data.frame)
      if (polling) state.link = accepted ? 'polling' : 'offline'
    } catch {
      if (!stopped && polling) state.link = 'offline'
    } finally { pending = false }
  }

  function close() {
    source?.close()
    source = null
  }
  function fallback() {
    close()
    polling = true
    retryAt = now() + 30000
    nextPoll = now() + 2000
    load()
  }
  function stream() {
    if (!connect) return fallback()
    lastEvent = now()
    failures = 0
    try { source = connect() } catch { return fallback() }
    const active = source
    source.addEventListener('frame', event => {
      if (stopped || source !== active) return
      try {
        if (!receive(JSON.parse(event.data))) return
        lastEvent = now()
        failures = 0
        polling = false
        state.link = 'stream'
      } catch { /* invalid frames do not reset the watchdog */ }
    })
    source.onerror = () => {
      if (!stopped && source === active && ++failures >= 3) fallback()
    }
  }

  function tick() {
    if (hidden()) return
    if (source && now() - lastEvent > 7000) {
      if (!polling) state.link = 'offline'
      fallback()
    }
    if (polling && now() - lastValid > 7000) state.link = 'offline'
    if (polling && now() >= nextPoll) {
      nextPoll = now() + 2000
      load()
    }
    // Continue polling until the candidate stream actually returns a valid frame.
    if (polling && !source && connect && now() >= retryAt) stream()
  }

  state.frame = null
  state.samples = []
  state.link = 'connecting'
  load(true)
  stream()
  timer = clock.setInterval(tick, 1000)
  return () => {
    stopped = true
    close()
    clock.clearInterval(timer)
  }
}
