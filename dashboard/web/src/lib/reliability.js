export const statusLabel = {
  ok: '成功', failed: '失败', missing: '缺测', stale: '过期', archived: '仅历史',
}

export function successRate(samples, failures) {
  if (!samples) return '—'
  if (!failures) return '100%'
  if (failures === samples) return '0%'
  const value = (samples - failures) * 100 / samples
  // Avoid rounding a real failure to perfect availability.
  if (value > 99.99) return '>99.99%'
  if (value < 0.01) return '<0.01%'
  return Number(value.toFixed(2)) + '%'
}

export function matrix(rows) {
  const targets = new Set()
  const lines = rows.map(row => {
    const key = JSON.stringify([row.instance, row.tag])
    const cells = new Map()
    for (const cell of row.cells) {
      targets.add(cell.target)
      cells.set(cell.target, { ...cell, key: JSON.stringify([row.instance, row.tag, cell.target]) })
    }
    return { ...row, key, cells }
  })
  const names = [...targets]
  for (const line of lines) line.columns = names.map(name => line.cells.get(name))
  return { lines, targets: names }
}

export function selection(lines, key) {
  const pairs = lines.flatMap(line => Array.from(line.cells.values(), cell => ({ line, cell })))
  return pairs.find(p => p.cell.key === key)
    || pairs.find(p => p.cell.status === 'failed')
    || pairs.find(p => p.cell.failures)
    || pairs.find(p => p.cell.samples)
    || pairs[0]
}

// Compare actual same-round evidence only. A different timestamp, omitted
// target, or historical config has no bearing on the selected observation.
export function compareRound(lines, { line, cell }) {
  if (!['ok', 'failed'].includes(cell.status)) return ''
  const tally = cells => {
    const same = cells.filter(c => c?.last_at === cell.last_at && ['ok', 'failed'].includes(c.status))
    return same.filter(c => c.status === 'failed').length + ' / ' + same.length
  }
  return '同轮探测中，此目标在 ' + tally(lines.map(l => l.cells.get(cell.target))) + ' 个出口失败，此出口有 ' +
    tally([...line.cells.values()]) + ' 个目标失败。'
}

export function incidentsInPeriod(cell, index, since, step) {
  if (index == null) return cell.incidents
  if (!cell.bins[index][1]) return []
  const start = since + index * step
  return cell.incidents.filter(event => event.start <= start + step && event.last > start)
}
