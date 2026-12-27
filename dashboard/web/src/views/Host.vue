<template>
  <div class="grid host">
    <div class="controls">
      <span class="muted small">整机 · 每 {{ snapshot?.interval || 5 }} 秒采样<span v-if="current"> · 最近更新 {{ shortTime(current.t) }}</span></span>
      <Seg v-model="span" :options="ranges" label="主机采样时间范围" />
    </div>
    <div v-if="error || stale" class="notice warn" role="status"><Icon name="warn" />{{ error || '采样已过期' }}，正在等待恢复。</div>
    <template v-if="current">
      <div class="grid cols-4">
        <Kpi label="CPU 使用率" :value="percent(current.cpu)"><span>{{ current.threads || '—' }} 个逻辑核心</span></Kpi>
        <Kpi label="内存使用率" :value="percent(current.memory)"><span v-if="current.ram">可用 {{ bytes(current.ram.available) }} / {{ bytes(current.ram.total) }}</span></Kpi>
        <Kpi label="数据盘使用率" :value="percent(current.disk?.percent)"><span v-if="current.disk">可用 {{ bytes(current.disk.free) }} / {{ bytes(current.disk.total) }}</span></Kpi>
        <Kpi label="运行时间" :value="current.uptime == null ? '—' : duration(current.uptime)"><span>面板运行 {{ duration(snapshot.now / 1000 - state.overview.health.started) }}</span></Kpi>
      </div>
      <div class="grid cols-2">
        <section v-for="item in charts" :key="item.name" class="card">
          <div class="card-head"><div><h2>{{ item.name }}</h2><p>{{ item.note }}</p></div></div>
          <div class="card-body">
            <Chart v-if="item.ready" :option="item.chart" :label="item.name" height="235px" />
            <div v-else class="empty">等待有效样本</div>
          </div>
        </section>
      </div>
      <div class="grid cols-2">
        <section class="card">
          <div class="card-head"><h2>各逻辑核心</h2><span class="muted small">最近一次采样</span></div>
          <div v-if="current.cores?.length" class="card-body cores">
            <div v-for="(v, i) in current.cores" :key="i" class="core">
              <div class="controls small"><span class="muted">CPU {{ i }}</span><b class="num">{{ percent(v) }}</b></div>
              <div class="bar-track"><div class="bar-fill" :style="{width: v + '%'}"></div></div>
            </div>
          </div>
          <div v-else class="empty">暂无分核读数</div>
        </section>
        <section class="card">
          <div class="card-head"><h2>存储与负载</h2></div>
          <div class="card-body">
            <dl class="kv num">
              <dt>平均负载</dt><dd>{{ current.loads?.join(' / ') || '—' }} <span class="muted small">（1 / 5 / 15 分钟）</span></dd>
              <dt>交换空间</dt><dd>{{ current.swap ? current.swap.total ? bytes(current.swap.used) + ' / ' + bytes(current.swap.total) : '未启用' : '—' }}</dd>
              <dt>数据盘已用</dt><dd>{{ current.disk ? bytes(current.disk.used) : '—' }}</dd>
              <dt>整机磁盘读取</dt><dd>{{ speed(current.read) }}</dd>
              <dt>整机磁盘写入</dt><dd>{{ speed(current.write) }}</dd>
            </dl>
            <p class="muted small">数据盘指面板账本所在分区。磁盘读写包含系统与其他服务的活动。</p>
            <NavLink to="network">查看网络状态 →</NavLink>
          </div>
        </section>
      </div>
      <span class="muted small">当前显示 {{ samples.length }} 个样本。主机资源仅保留最近一小时的内存记录，面板重启后重新采样。图表时间采用浏览器时区。</span>
    </template>
    <div v-else class="card empty" role="status">正在等待主机资源采样…</div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { state } from '../lib/state.js'
import { get } from '../lib/api.js'
import { rate, bytes, duration, shortTime, shortBytes } from '../lib/format.js'
import { axisBase, legendBase, tooltipBase, tipRows } from '../lib/charts.js'
import Chart from '../components/Chart.vue'
import Kpi from '../components/Kpi.vue'
import Seg from '../components/Seg.vue'
import Icon from '../components/Icon.vue'
import NavLink from '../components/NavLink.vue'

const ranges = [{ value: 300, label: '5 分钟' }, { value: 900, label: '15 分钟' }, { value: 3600, label: '1 小时' }]
const span = ref(900)
const snapshot = shallowRef(null)
const current = computed(() => snapshot.value?.current)
const error = ref('')
const stale = computed(() => current.value && snapshot.value.now - current.value.t > 15000)
const samples = computed(() => snapshot.value.series.filter(s => s.t >= snapshot.value.now - span.value * 1000))
const percent = v => v == null ? '—' : v.toFixed(1) + '%'
const speed = v => v == null ? '—' : rate(v)

function makeChart(name, note, pairs, format, scale, max) {
  const t = state.tokens
  const series = pairs.map(([key, label], i) => {
    const data = []
    let last = null
    for (const row of samples.value) {
      if (last && row.t - last > snapshot.value.interval * 3000) data.push([last + 1, null])
      data.push([row.t, row[key]])
      last = row.t
    }
    return { name: label, data, type: 'line', showSymbol: samples.value.length === 1, connectNulls: false,
      lineStyle: { width: 2 }, itemStyle: { color: t.series[i] }, areaStyle: { opacity: 0.08, color: t.series[i] } }
  })
  return { name, note, ready: series.some(s => s.data.some(d => d[1] != null)), chart: {
    animation: false, color: t.series, legend: legendBase(t), grid: { left: 56, right: 12, top: 36, bottom: 24 },
    xAxis: { type: 'time', ...axisBase(t), splitLine: { show: false }, axisLabel: { color: t.muted, hideOverlap: true, formatter: v => shortTime(v) } },
    yAxis: { type: 'value', min: 0, max, ...axisBase(t), axisLabel: { color: t.muted, formatter: scale } },
    tooltip: tooltipBase(t, { trigger: 'axis', formatter: ps => tipRows(shortTime(ps[0]?.value[0]), ps.map(p => ({
      name: p.seriesName, value: format(p.value[1]), color: p.color,
    }))) }), series,
  } }
}
const charts = computed(() => [
  makeChart('CPU 与内存', '整机使用率', [['cpu', 'CPU'], ['memory', '内存']], percent, v => v + '%', 100),
  makeChart('磁盘吞吐', '整机读写速率', [['read', '读取'], ['write', '写入']], speed, v => shortBytes(v) + '/s'),
])
let timer, busy = false
async function load() {
  if (busy || document.hidden) return
  busy = true
  try {
    const previous = snapshot.value?.series || []
    const next = await get('api/resources', { seconds: 3600, after: previous.at(-1)?.t })
    if (next.incremental) {
      next.series = previous.filter(r => r.t >= next.now - 3600000).concat(next.series)
    }
    snapshot.value = next
    error.value = ''
  }
  catch (e) { error.value = e.message }
  finally { busy = false }
}
onMounted(() => {
  load()
  timer = setInterval(load, 5000)
  document.addEventListener('visibilitychange', load)
})
onBeforeUnmount(() => { clearInterval(timer); document.removeEventListener('visibilitychange', load) })
</script>

<style scoped>
.controls { display:flex; justify-content:space-between; flex-wrap:wrap; align-items:center; gap:8px; }
.cores { display:grid; grid-template-columns:repeat(auto-fill,minmax(120px,1fr)); gap:16px; }
.core { display:grid; gap:6px; }
.kv { gap:10px 16px; }
</style>
