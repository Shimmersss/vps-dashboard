import { axisBase, legendBase, tooltipBase, tipRows } from './charts.js'
import { shortTime, shortBytes } from './format.js'

// Keep real gaps on the time axis and give single samples a bounded extent.
// Daily rows already use the site's calendar date. Do not convert them to UTC.
export function xraySeries(t, rows, keys, names, format, type = 'line', step = 2000) {
  const daily = type === 'day'
  const bars = type !== 'line'
  const time = ts => daily ? new Date(ts).toLocaleDateString('zh-CN') : shortTime(ts, bars)
  const single = rows.length === 1 && !daily ? { min: rows[0].t - step, max: rows[0].t + step } : {}
  return {
    animation: false,
    color: [t.up, t.down],
    legend: legendBase(t, { data: names }),
    grid: { left: 55, right: 22, top: 34, bottom: 30 },
    tooltip: tooltipBase(t, {
      trigger: 'axis',
      formatter: points => {
        if (!points.length) return ''
        const ts = rows[points[0].dataIndex].t
        return tipRows(time(ts), points.map(p => {
          const n = rows[p.dataIndex][keys[p.seriesIndex]]
          return { name: p.seriesName, color: p.color, value: n == null ? '—' : format(n) }
        }))
      },
    }),
    xAxis: {
      type: daily ? 'category' : 'time', ...axisBase(t), ...single, splitLine: { show: false },
      data: daily ? rows.map(row => time(row.t)) : undefined,
      axisLabel: { color: t.muted, hideOverlap: true, fontSize: 11, formatter: daily ? v => v : time },
    },
    yAxis: {
      type: 'value', ...axisBase(t), axisLine: { show: false },
      axisLabel: { color: t.muted, fontSize: 11, formatter: v => shortBytes(v) + (bars ? '' : '/s') },
    },
    series: keys.map((key, i) => ({
      name: names[i], type: bars ? 'bar' : 'line', showSymbol: rows.length === 1, connectNulls: false,
      stack: bars ? 'bytes' : undefined, barMaxWidth: 28,
      data: rows.map(row => daily ? row[key] : [row.t, row[key]]),
    })),
  }
}
