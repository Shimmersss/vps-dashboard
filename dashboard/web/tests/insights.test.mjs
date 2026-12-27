import test from 'node:test'
import assert from 'node:assert/strict'
import { budgetKey, GIB, parseBudget, peakHour, reportCsv, total } from '../src/lib/insights.js'

test('budgets retain fractional GiB and cannot silently become zero or overflow', () => {
  assert.equal(parseBudget('0.01'), Math.round(0.01 * GIB))
  assert.equal(parseBudget('1.5'), GIB + GIB / 2)
  assert.equal(parseBudget(' 12 '), GIB * 12)
  for (const value of [null, '', ' ', 'NaN', 'Infinity', -1, 0, 0.005, 1e-30, 100000000000000000, 'not a number']) {
    assert.equal(parseBudget(value), null)
  }
})

test('browser budgets are scoped by site path, account, source and selected instance', () => {
  const scopes = [['/ops', 'a', 'singbox', ''], ['/ops', 'a', 'xray', ''], ['/ops', 'a', 'xray', 'b'],
    ['/ops', 'b', 'xray', 'b'], ['/panel', 'b', 'xray', 'b']]
  assert.equal(new Set(scopes.map(scope => budgetKey(...scope))).size, scopes.length)
  assert.equal(budgetKey('/ops', 'a', 'singbox', 'old'), budgetKey('/ops', 'a', 'singbox', ''))
})

test('no record is distinct from recorded zero and neither invents a peak', () => {
  assert.equal(total({ upload: 0, download: null }), null)
  assert.equal(total({ upload: 0, download: 0 }), 0)
  assert.equal(peakHour({ '2024-03-01': [null, 0] }), null)
  assert.deepEqual(peakHour({ '2024-03-01': [null, 9], '2024-03-02': [10, 0] }), { day: '2024-03-02', hour: 0, value: 10 })
})

test('CSV exports only dated aggregates, retains blank cells and shields identity fields', () => {
  const first = { day: '2024-02-02', upload: null, download: null, covered: false }
  const second = { day: '2024-02-03', upload: 110, download: 900, covered: true }
  const today = { day: '2024-02-04', upload: 0, download: 0, covered: true }
  const result = reportCsv({
    timezone: 'Asia/Shanghai', engine: 'xray', as_of: '2024-02-04T11:47:00+08:00',
    previous: { days: [first] }, current: { days: [second] }, today,
    hours: { [second.day]: [1010, ...Array(23).fill(null)], [today.day]: Array(24).fill(0) },
    estimated_hours: false, estimated_days: [], inconsistent_days: [], ranking: [{ key: '=private()' }], instances: ['192.0.2.1'],
  })
  assert.ok(result.startsWith('\uFEFF'))
  assert.doesNotMatch(result, /private|192\.0\.2\.1/)
  const lines = result.trim().split('\r\n')
  assert.equal(lines.length, 4)
  assert.ok(lines.every(line => line.split(',').length === 34))
  assert.match(lines[1], /"无记录","","",""/)
  assert.match(lines[2], /"110","900","1010","按增量","1010"/)
  assert.match(lines[3], /"今日","2024-02-04","有记录","0","0","0"/)
})

test('CSV flags estimated dates individually and distinguishes missing hour samples', () => {
  const dates = ['2024-02-01', '2024-02-02', '2024-02-03', '2024-02-04']
  const days = dates.map(day => ({ day, upload: 0, download: 1, covered: true }))
  const csv = reportCsv({
    timezone: 'UTC', engine: 'singbox', as_of: '2024-02-04T04:00:00+00:00',
    previous: { days: [] }, current: { days: days.slice(0, 3) }, today: days[3],
    hours: Object.fromEntries(dates.map((date, i) => [date, [i === 2 ? null : 1, ...Array(23).fill(null)]])),
    estimated_hours: true, estimated_days: dates.slice(0, 2), inconsistent_days: [dates[1]],
  })
  const qualities = csv.trim().split('\r\n').slice(1).map(line => line.split(',')[9])
  assert.deepEqual(qualities, ['"可能含估算"', '"可能含估算、与日账不一致"', '"无记录"', '"按增量"'])
})
