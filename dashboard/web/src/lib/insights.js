export const GIB = 1024 ** 3
export const total = row => row?.upload == null || row?.download == null ? null : row.upload + row.download
export const hourLabel = hour => String(hour).padStart(2, '0') + ':00'

export function peakHour(hours) {
  let peak = null
  for (const [day, bins] of Object.entries(hours)) {
    bins.forEach((value, hour) => {
      if (value > 0 && (!peak || value > peak.value)) peak = { day, hour, value }
    })
  }
  return peak
}

export function parseBudget(value) {
  if (value == null || String(value).trim() === '') return null
  const amount = Number(value)
  if (!Number.isFinite(amount) || amount < 0.01 || !Number.isSafeInteger(Math.round(amount * GIB))) return null
  return Math.round(amount * GIB)
}

export function budgetKey(base, user, engine, instance) {
  return 'joysol:budget:' + JSON.stringify([base, user, engine, engine === 'xray' ? instance : ''])
}

// The report contains only daily/hourly totals. Do not serialize IPs, node tags, user or budget.
export function reportCsv(report) {
  const columns = ['内核', '时区', '截至', '周期', '日期', '日记录', '上传 (B)', '下载 (B)', '合计 (B)', '小时口径',
    ...Array.from({ length: 24 }, (_, h) => hourLabel(h) + ' (B)')]
  const rows = [columns]
  const append = (period, row) => {
    const hours = report.hours[row.day]
    const labels = []
    if (report.estimated_days.includes(row.day)) labels.push('可能含估算')
    if (report.inconsistent_days.includes(row.day)) labels.push('与日账不一致')
    const quality = !hours ? '' : labels.join('、') || (hours.some(v => v != null) ? '按增量' : '无记录')
    rows.push([report.engine, report.timezone, report.as_of, period, row.day,
      !row.covered ? total(row) == null ? '无记录' : '部分记录' : '有记录',
      row.upload, row.download, total(row), quality, ...(hours || Array(24).fill(null))])
  }
  for (const row of report.previous.days) append('上期', row)
  for (const row of report.current.days) append('本期', row)
  append('今日', report.today)
  return '\uFEFF' + rows.map(row => row.map(value => '"' + String(value ?? '').replaceAll('"', '""') + '"').join(',')).join('\r\n') + '\r\n'
}
