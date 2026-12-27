// Exact predicates mirror Store.history. Never forward arbitrary hash parameters to the API.
const exactKeys = ['ip', 'domain', 'protocol', 'inbound', 'outbound']
export const windows = [
  ['all', '全部时间'], ['15m', '近 15 分钟'], ['1h', '近 1 小时'], ['6h', '近 6 小时'],
  ['24h', '近 24 小时'], ['7d', '近 7 天'], ['30d', '近 30 天'], ['90d', '近 90 天'],
]

export function filtersFrom(query = {}, live = false) {
  const n = Number(query.min_bytes)
  const filters = {
    q: String(query.q || '').slice(0, 100),
    ip: String(query.ip || '').slice(0, 64),
    domain: String(query.domain || '').slice(0, 512),
    protocol: String(query.protocol || '').slice(0, 100),
    inbound: String(query.inbound || '').slice(0, 300),
    outbound: String(query.outbound || '').slice(0, 300),
    min_bytes: Number.isSafeInteger(n) && n > 0 ? n : 0,
  }
  if (live) filters.transferring = query.transferring === true || query.transferring === '1'
  else filters.since = windows.some(([id]) => id === query.since) ? query.since : 'all'
  return filters
}

export function groupQuery(row) {
  return { ip: row.ip, domain: row.domain, inbound: row.inbound, protocol: row.protocol }
}

export function snapshot(data) {
  const at = data.at || Date.now()
  return {
    at,
    rows: data.rows.map(r => ({
      ...r, rate: r.ru + r.rd, total: r.up + r.down,
      age: r.started ? Math.max(0, (at - r.started) / 1000) : null,
    })),
  }
}

export function filterConnections(rows, filters) {
  const term = filters.q.trim().toLowerCase()
  const exact = { ...filters, domain: filters.domain.toLowerCase().replace(/\.+$/, '') || filters.domain }
  const keys = exactKeys.filter(k => exact[k])
  return rows.filter(row =>
    row.total >= filters.min_bytes &&
    (!filters.transferring || row.rate > 0) &&
    keys.every(k => row[k] === exact[k]) &&
    (!term || [row.ip, row.domain, row.destination, row.protocol, row.inbound, row.outbound, row.rule_label, row.rule, row.chain]
      .some(v => String(v || '').toLowerCase().includes(term))),
  )
}

export function filterClients(rows, query, status) {
  const term = query.trim().toLowerCase()
  return rows.filter(row => {
    if (status === 'online' && !row.online) return false
    if (status === 'offline' && row.online) return false
    if (status === 'banned' && !row.banned) return false
    return !term || [row.ip, row.location, row.isp, row.asn, row.asn && 'AS' + row.asn]
      .some(v => String(v || '').toLowerCase().includes(term))
  })
}

export function summarize(rows) {
  const ips = new Set()
  let ru = 0, rd = 0, bytes = 0, online = 0
  for (const row of rows) {
    ips.add(row.ip)
    ru += row.ru
    rd += row.rd
    bytes += row.total
    online += row.online || 0
  }
  return { ips: ips.size, ru, rd, bytes, online }
}

// Redact internal IDs, raw rules, destination addresses and ban notes by construction.
const columns = {
  live: ['ip', 'domain', 'protocol', 'inbound', 'outbound', 'up', 'down', 'ru', 'rd', 'started'],
  ips: ['ip', 'location', 'isp', 'asn', 'connections', 'upload', 'download', 'total', 'first_seen', 'last_seen', 'banned'],
}

function csvCell(value) {
  const text = String(value ?? '')
  const safe = /^[\s\u0000-\u001f]*[=+@\-＝＋＠－]/.test(text) ? "'" + text : text
  return '"' + safe.replaceAll('"', '""') + '"'
}

export function csv(kind, rows, at) {
  const keys = columns[kind]
  const lines = [keys.concat('sampled_at_ms').join(',')]
  for (const row of rows) lines.push([...keys.map(k => csvCell(row[k])), csvCell(at)].join(','))
  return '\ufeff' + lines.join('\r\n') + '\r\n'
}

export function download(kind, rows, at) {
  const url = URL.createObjectURL(new Blob([csv(kind, rows, at)], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'joysol-' + kind + '-' + at + '.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}

// Compare identifiers across the complete snapshots. A changed rate or filter does not
// turn a long-lived connection into a new connection.
export function compareSnapshots(baseline, latest, filters) {
  const before = new Map(baseline.rows.map(r => [r.id, r.started]))
  const now = new Map(latest.rows.map(r => [r.id, r.started]))
  const added = new Set(latest.rows.filter(r => !before.has(r.id) || before.get(r.id) !== r.started).map(r => r.id))
  const gone = filterConnections(baseline.rows, filters).filter(r => !now.has(r.id) || now.get(r.id) !== r.started)
  return { added, gone }
}
