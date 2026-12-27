import { state } from './state.js'
import { BASE, get } from './api.js'
import { createTransport } from './transport.js'

let dispose
export function startLive() {
  stopLive()
  dispose = createTransport({
    state,
    read: seconds => get('api/live', { seconds }),
    connect: typeof EventSource === 'undefined' ? null : () => new EventSource(BASE + '/api/stream'),
    hidden: () => document.hidden,
  })
}

export function stopLive() {
  dispose?.()
  dispose = null
}
