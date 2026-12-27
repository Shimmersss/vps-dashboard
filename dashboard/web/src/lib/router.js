// Minimal hash router: #/view?key=value. Keeps the page path (and thus the API base) stable.
import { reactive } from 'vue'

import { ROUTES } from './navigation.js'
export { ROUTES }

export const route = reactive({ name: 'overview', query: {}, ip: '' })

function parse() {
  const raw = location.hash.replace(/^#\/?/, '')
  const [name, qs] = raw.split('?')
  route.ip = ''
  route.name = ROUTES.some(r => r.name === name) ? name : 'overview'
  route.query = Object.fromEntries(new URLSearchParams(qs || ''))
}

// Navigation updates state directly; the hash only mirrors it (embedded viewers may not route hashes).
export function go(name, query = {}, { replace = false } = {}) {
  const clean = Object.fromEntries(Object.entries(query).filter(([, v]) => v !== '' && v != null))
  route.ip = ''
  route.name = ROUTES.some(r => r.name === name) ? name : 'overview'
  route.query = clean
  const qs = new URLSearchParams(clean).toString()
  const hash = '#/' + route.name + (qs ? '?' + qs : '')
  if (hash !== location.hash) {
    try { history[replace ? 'replaceState' : 'pushState'](null, '', hash) } catch { /* embedded frame */ }
  }
}

export function openIp(ip) { route.ip = ip }
export function closeIp() { route.ip = '' }

export function initRouter() {
  parse()
  addEventListener('hashchange', parse)
}
