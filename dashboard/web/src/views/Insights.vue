<template>
  <div class="grid insights" :aria-busy="busy">
    <div class="controls">
      <div class="toolbar">
        <select v-if="isXray" v-model="state.xrayInstance" class="input" aria-label="Xray 实例">
          <option value="">全部 Xray</option>
          <option v-for="i in instances" :key="i.id" :value="i.id">{{ i.label }}</option>
        </select>
        <Seg v-model="span" :options="ranges" label="分析周期" />
        <span class="muted small">截至昨天 · {{ data?.timezone || state.overview?.timezone }}</span>
      </div>
      <div class="toolbar">
        <span v-if="data" class="muted small num">快照 {{ data.as_of.slice(5, 16).replace('T', ' ') }}</span>
        <button class="btn sm" type="button" :disabled="!data || busy" title="导出日流量与小时明细，不含客户端和节点标识" @click="download">
          <Icon name="download" :size="14" />导出 CSV
        </button>
      </div>
    </div>
    <div v-if="error" class="notice bad" role="alert">
      <span>{{ error }}</span>
      <button type="button" class="btn sm" :disabled="busy" @click="load">重试</button>
    </div>
    <div v-if="!data && !error" class="card empty" role="status">正在汇总流量记录…</div>
    <template v-if="data">
      <div class="grid cols-4">
        <Kpi :label="'本期流量 · ' + span + ' 天'" :value="amount(total(data.current))">
          <span>↓ {{ amount(data.current.download) }}</span><span>↑ {{ amount(data.current.upload) }}</span>
        </Kpi>
        <Kpi label="较上期变化" :value="change">
          <span>{{ comparisonNote }}</span>
        </Kpi>
        <Kpi label="今天已记录" :value="amount(total(data.today))">
          <span>↓ {{ amount(data.today.download) }}</span><span>↑ {{ amount(data.today.upload) }}</span>
        </Kpi>
        <Kpi label="单小时峰值 · 含今天" :value="amount(peak?.value)">
          <span>{{ peak ? peak.day + ' · ' + hourLabel(peak.hour) : '暂无正流量记录' }}</span>
        </Kpi>
      </div>

      <div class="grid cols-21">
        <section class="card">
          <div class="card-head">
            <div>
              <h2>每日用量对比</h2>
              <p class="num">本期 {{ period(data.current) }} · 上期 {{ period(data.previous) }}</p>
            </div>
            <Seg v-model="metric" :options="metrics" label="流量方向" />
          </div>
          <div class="card-body">
            <Chart v-if="total(data.current) != null || total(data.previous) != null" :option="chart" label="本期与上期逐日流量" height="224px" replace />
            <div v-else class="empty">暂无已结束自然日的流量记录</div>
            <div class="summary small num">
              <span v-if="peakDay">本期最高 {{ peakDay.day }} · <b>{{ bytes(dayValue(peakDay)) }}</b></span>
              <span class="muted" title="覆盖天数只计零点已接入且各来源都有记录的日期">日账覆盖 · 本期 {{ data.current.covered }} / {{ span }} 天 · 上期 {{ data.previous.covered }} / {{ span }} 天</span>
            </div>
          </div>
        </section>
        <InsightsBudget :month="data.month" :storage-key="storageKey" />
      </div>

      <InsightsHeatmap :key="data.today.day + '-' + span" :report="data" />
      <section class="card">
        <div class="card-head">
          <div>
            <h2>{{ isXray ? '入站节点' : '客户端' }}用量排行</h2>
            <p>前 10 名 · 占{{ rankToday ? '今日' : '本期' }}已记录总量的比例</p>
          </div>
          <Seg v-model="rankToday" :options="rankOptions" label="排行日期" />
        </div>
        <div class="card-body flush table-wrap">
          <table v-if="ranking.length" class="data">
            <thead><tr><th>排名</th><th>{{ isXray ? '入站节点' : '来源 IP' }}</th><th class="right">下载</th><th class="right">上传</th><th class="right">合计</th><th>占比</th></tr></thead>
            <tbody>
              <tr v-for="(row, index) in ranking" :key="row.instance + ':' + row.key">
                <td class="num muted">{{ String(index + 1).padStart(2, '0') }}</td>
                <td>
                  <template v-if="isXray">
                    <b>{{ nodeLabel(row) }}</b>
                    <span class="sub">{{ instanceLabel(row.instance) }} · {{ row.key }}</span>
                  </template>
                  <IpCell v-else :ip="row.key" />
                </td>
                <td class="right">{{ bytes(row.download) }}</td>
                <td class="right">{{ bytes(row.upload) }}</td>
                <td class="right"><b>{{ bytes(total(row)) }}</b></td>
                <td>
                  <div class="share num">
                    <div class="bar-track"><div class="bar-fill" :style="{ width: row.share }"></div></div>
                    <span>{{ row.share }}</span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
          <div v-else class="empty">所选周期暂无用量</div>
        </div>
      </section>
      <div class="muted small">
        {{ isXray ? '只统计所选实例的原生入站增量，跨日采样中断期间的增量记入恢复日。' : '按 sing-box 每次写入账本的流量增量统计。' }}
        日账覆盖只计零点已接入且各来源都有记录的日期。日记录无法确认全天采集连续。夏令时回拨重复的小时合并展示。
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import Icon from '../components/Icon.vue'
import IpCell from '../components/IpCell.vue'
import Chart from '../components/Chart.vue'
import Seg from '../components/Seg.vue'
import Kpi from '../components/Kpi.vue'
import InsightsBudget from '../components/InsightsBudget.vue'
import InsightsHeatmap from '../components/InsightsHeatmap.vue'
import { get, BASE } from '../lib/api.js'
import { state } from '../lib/state.js'
import { bytes, shortBytes } from '../lib/format.js'
import { axisBase, legendBase, tipRows, tooltipBase } from '../lib/charts.js'
import { budgetKey, hourLabel, peakHour, reportCsv, total } from '../lib/insights.js'

const ranges = [7, 14, 30].map(value => ({ value, label: value + ' 天' }))
const metrics = [{ value: 'total', label: '合计' }, { value: 'download', label: '下载' }, { value: 'upload', label: '上传' }]
const rankOptions = [{ value: false, label: '本期' }, { value: true, label: '今天' }]
const span = ref(7)
const metric = ref('total')
const rankToday = ref(false)
const data = shallowRef(null)
const error = ref('')
const busy = ref(false)
const isXray = computed(() => state.engine === 'xray')
const instances = computed(() => state.xray?.instances || state.overview?.xray?.instances || [])
const instance = computed(() => isXray.value ? state.xrayInstance : '')
const storageKey = computed(() => budgetKey(BASE, state.overview?.user, state.engine, instance.value))
const instanceLabel = id => instances.value.find(i => i.id === id)?.label || id
const nodeLabel = row => state.xray?.nodes?.find(n => n.instance === row.instance && n.tag === row.key)?.label || row.key
const period = row => row.start.slice(5) + ' – ' + row.end.slice(5)
const amount = value => value == null ? '—' : bytes(value)
const peak = computed(() => peakHour(data.value.hours))
const dayValue = day => metric.value === 'total' ? total(day) : day[metric.value]
const peakDay = computed(() => data.value.current.days.reduce((best, day) =>
  dayValue(day) > (best ? dayValue(best) : 0) ? day : best, null))
const change = computed(() => {
  const value = data.value.change
  return value == null ? '—' : (value > 0 ? '+' : '') + (value * 100).toFixed(1) + '%'
})
const comparisonNote = computed(() => {
  const d = data.value
  if (d.change != null) return '上期 ' + amount(total(d.previous))
  return d.current.covered < span.value || d.previous.covered < span.value ? '两期记录不全，暂不计算' : '上期用量为零'
})
const ranking = computed(() => {
  const rows = rankToday.value ? data.value.today_ranking : data.value.ranking
  const denominator = total(rankToday.value ? data.value.today : data.value.current)
  return rows.map(row => ({ ...row, share: denominator ? (total(row) / denominator * 100).toFixed(1) + '%' : '—' }))
})

const chart = computed(() => {
  const t = state.tokens
  const d = data.value
  const color = metric.value === 'upload' ? t.up : t.down
  return {
    animation: false,
    grid: { left: 48, right: 12, top: 34, bottom: 26 },
    legend: legendBase(t),
    tooltip: tooltipBase(t, {
      trigger: 'axis', axisPointer: { type: 'shadow', shadowStyle: { color: t.grid, opacity: 0.35 } },
      formatter: items => {
        const i = items[0]?.dataIndex
        if (i == null) return ''
        return tipRows('第 ' + (i + 1) + ' 天', [d.current, d.previous].map((group, index) => ({
          name: (index ? '上期 ' : '本期 ') + group.days[i].day,
          value: amount(dayValue(group.days[i])), color: index ? t.muted : color,
        })))
      },
    }),
    xAxis: { type: 'category', ...axisBase(t), data: d.current.days.map(day => day.day.slice(5)), splitLine: { show: false } },
    yAxis: { type: 'value', ...axisBase(t), axisLine: { show: false }, axisLabel: { color: t.muted, fontSize: 11, formatter: shortBytes } },
    series: [
      { name: '本期', type: 'bar', data: d.current.days.map(dayValue), barMaxWidth: 32, itemStyle: { color, borderRadius: [4, 4, 0, 0] } },
      { name: '上期', type: 'line', data: d.previous.days.map(dayValue), symbol: 'circle', symbolSize: 5, itemStyle: { color: t.muted }, lineStyle: { type: 'dashed', width: 2 } },
    ],
  }
})

let generation = 0
async function load() {
  const request = ++generation
  data.value = null
  error.value = ''
  busy.value = true
  try {
    const report = await get('api/insights', { engine: state.engine, days: span.value, instance: instance.value })
    if (request !== generation) return
    if (report?.engine !== state.engine) throw new Error('未能读取此来源的分析记录')
    rankToday.value = !report.ranking.length && !!report.today_ranking.length
    data.value = report
  } catch (e) {
    if (request === generation) error.value = e.message
  } finally {
    if (request === generation) busy.value = false
  }
}
watch([span, instance, () => state.engine, () => state.engineInitialized], () => {
  if (state.engineInitialized) load()
}, { immediate: true })
onBeforeUnmount(() => { generation++ })

function download() {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([reportCsv(data.value)], { type: 'text/csv;charset=utf-8' }))
  a.download = 'traffic-' + data.value.engine + '-' + data.value.today.day + '-' + span.value + 'd.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
</script>

<style scoped>
.insights { grid-template-columns: minmax(0, 1fr); }
.summary, .controls, .share { display: flex; align-items: center; gap: 12px; justify-content: space-between; }
.controls, .summary { flex-wrap: wrap; }
.controls select { max-width: 100%; }
.table-wrap { border-radius: 0 0 var(--radius) var(--radius); }
.share .bar-track { flex: 1; min-width: 56px; }
.share span { min-width: 52px; text-align: right; }
.bar-fill { background: var(--accent); }
@media (min-width: 1181px) {
  .insights .cols-21 { grid-template-columns: minmax(0, 2fr) minmax(320px, 1fr); }
}
</style>
