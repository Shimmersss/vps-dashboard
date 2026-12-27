<template>
  <div class="grid">
    <TrafficOverview :ready="liveReady" :up="state.frame?.up" :down="state.frame?.down" :history="state.samples"
      :today-up="totals.today_upload" :today-down="totals.today_download" :total="totals.upload + totals.download"
      :since="totals.tracking_since" online-label="在线客户端 / 连接" :online="liveReady ? state.frame.online_ips + ' / ' + state.frame.active : '—'">
      <span>{{ num(totals.ips) }} 个 IP · {{ num(totals.connections) }} 次连接</span>
    </TrafficOverview>
    <div v-if="sideError" class="notice warn">{{ sideError }}</div>
    <div class="grid distribution-row">
      <section class="card">
        <div class="card-head">
          <div><h2>流量趋势</h2><p>{{ trendNote }}</p></div>
          <div class="toolbar">
            <Seg v-model="trendBy" :options="[{ value: 'outbound', label: '按出口' }, { value: 'inbound', label: '按入口' }, { value: '', label: '上下行' }]" label="分组" />
            <Seg v-model="trendRange" :options="ranges" label="时间范围" />
          </div>
        </div>
        <div class="card-body"><Chart v-if="trend" :option="trendChart" height="240px" label="流量趋势柱状图" replace /></div>
      </section>
      <TrafficShare :rows="shares" :heading="trendBy === 'inbound' ? '入口占比' : trendBy === 'outbound' ? '出口占比' : '上下行占比'" :note="ranges.find(r => r.value === trendRange).label" />
    </div>

    <section class="card">
      <div class="card-head">
        <div><h2>出口节点</h2><p>{{ probeNote }}</p></div>
        <div class="toolbar"><NavLink class="btn sm" to="reliability">可靠性</NavLink><NavLink class="btn sm" to="exits">详情</NavLink></div>
      </div>
      <div class="card-body">
        <div class="exit-grid">
          <div v-for="o in outbounds" :key="o.tag" class="exit">
            <div class="exit-head">
              <b>{{ o.label }}</b>
              <Status v-if="probe(o.tag)" :kind="probe(o.tag).ok ? 'good' : 'bad'" :text="probe(o.tag).ok ? '可用' : '失败'" />
              <span v-else class="tag">{{ o.probe ? '待探测' : '不支持探测' }}</span>
            </div>
            <span class="exit-ip">{{ probe(o.tag)?.exit_ip || '—' }}</span>
            <span class="small muted">{{ probe(o.tag)?.geo ? probe(o.tag).geo.location + ' · ' + probe(o.tag).geo.isp : o.type + (o.server ? ' · ' + o.server : '') }}</span>
            <div class="latency">
              <span>当前 {{ liveReady ? rate(outRate(o.tag)) : '—' }}</span>
              <span v-for="(v, k) in (probe(o.tag)?.targets || {})" :key="k">{{ k }} {{ v.ok ? v.total_ms + ' ms' : '✕' }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <div class="grid cols-2">
      <section class="card">
        <div class="card-head"><div><h2>热门目标</h2><p>最近 24 小时，按流量</p></div><NavLink class="btn sm" to="history" :query="{ since: '24h' }">全部</NavLink></div>
        <div class="card-body">
          <ol class="rank">
            <li v-for="r in topDomains" :key="r.k">
              <div class="r-top"><span :title="r.k">{{ r.k }}</span><span class="num muted">{{ bytes(r.upload + r.download) }}</span></div>
              <div class="bar-track"><div class="bar-fill" :style="{ width: pct(r, topDomains) }"></div></div>
            </li>
            <li v-if="!topDomains.length" class="muted small">暂无数据</li>
          </ol>
        </div>
      </section>
      <section class="card">
        <div class="card-head"><div><h2>活跃客户端</h2><p>最近 24 小时，按流量</p></div><NavLink class="btn sm" to="clients">全部</NavLink></div>
        <div class="card-body">
          <ol class="rank">
            <li v-for="r in topIps" :key="r.k">
              <div class="r-top">
                <span><IpCell :ip="r.k" /> <span class="muted small">{{ r.location }} · {{ r.isp }}</span></span>
                <span class="num muted">{{ bytes(r.upload + r.download) }}<span v-if="online(r.k)" class="tag on">{{ online(r.k) }} 在线</span></span>
              </div>
              <div class="bar-track"><div class="bar-fill" :style="{ width: pct(r, topIps) }"></div></div>
            </li>
            <li v-if="!topIps.length" class="muted small">暂无数据</li>
          </ol>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import NavLink from '../components/NavLink.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Chart from '../components/Chart.vue'
import TrafficOverview from '../components/TrafficOverview.vue'
import TrafficShare from '../components/TrafficShare.vue'
import { colorFor } from '../lib/charts.js'
import Seg from '../components/Seg.vue'
import Status from '../components/Status.vue'
import IpCell from '../components/IpCell.vue'
import { state, label, outboundTags, inboundKeys } from '../lib/state.js'
import { get } from '../lib/api.js'
import { bytes, rate, num, datetime } from '../lib/format.js'
import { trendOption } from '../lib/options.js'

const ranges = [{ value: '24h', label: '24 小时' }, { value: '7d', label: '7 天' }, { value: '30d', label: '30 天' }]
const trendError = ref('')
const sideError = ref('')
const trendBy = ref('outbound')
const trendRange = ref('24h')
const trend = ref(null)
const probes = ref({})
const topDomains = ref([])
const topIps = ref([])

const totals = computed(() => state.overview?.totals || { upload: 0, download: 0, today_upload: 0, today_download: 0, connections: 0, ips: 0 })
const liveReady = computed(() => !!state.frame && state.frame.health?.connected !== false && state.link !== 'offline')
const outbounds = computed(() => state.overview?.topology?.outbounds || [])

const trendKeys = computed(() => trendBy.value === 'inbound' ? inboundKeys() : outboundTags())
const trendChart = computed(() => trendOption(state.tokens, trend.value, trendKeys.value, k => label(trendBy.value === 'inbound' ? 'inbound' : 'outbound', k), { split: !trendBy.value }))
const shares = computed(() => {
  const data = trend.value?.series || []
  const sum = values => values.reduce((a,b) => a+b, 0)
  if (!trendBy.value) return ['down','up'].map((key,i) => ({
    label: i ? '上传' : '下载', value: sum(data.map(s => sum(s[key]))),
  }))
  return data.map(s => ({ label: label(trendBy.value, s.key), value: sum(s.up) + sum(s.down),
    color: colorFor(state.tokens, trendKeys.value, s.key) }))
})
const trendNote = computed(() => {
  if (trendError.value) return trendError.value
  const d = trend.value
  if (!d) return '加载中…'
  const unit = d.step >= 3600 ? (d.step / 3600) + ' 小时' : (d.step / 60) + ' 分钟'
  const est = d.source === 'series_hour' && d.estimated_before && d.buckets[0] < d.estimated_before ? '；升级前的小时数据按连接最后活动时间估算' : d.source === 'series_minute' && d.series_since && d.buckets[0] < d.series_since ? '；分钟级数据自升级时开始记录' : ''
  return '每柱 ' + unit + est
})
const probeNote = computed(() => {
  const at = Math.max(0, ...Object.values(probes.value).map(p => p.at || 0))
  return at ? '最近探测 ' + datetime(at * 1000) + '；实时速率来自内核事件' : (state.overview?.features?.probes ? '首次探测将在服务启动后数分钟内完成' : '出口探测已关闭')
})

const probe = tag => probes.value[tag]
const outRate = tag => (state.frame?.out?.[tag] || [0, 0]).reduce((a, b) => a + b, 0)
const online = ip => state.frame?.ips?.[ip]?.online || 0
const pct = (r, list) => {
  const max = Math.max(1, ...list.map(x => x.upload + x.download))
  return Math.max(2, (r.upload + r.download) * 100 / max) + '%'
}

let requestId = 0
async function loadTrend() {
  const id = ++requestId
  try {
    const result = await get('api/series', { range: trendRange.value, by: trendBy.value })
    if (id === requestId) { trend.value = result; trendError.value = '' }
  } catch (e) { if (id === requestId) trendError.value = '趋势加载失败，' + e.message }
}
async function loadSide() {
  try {
    const [p, d, i] = await Promise.all([get('api/probes', { hours: 1 }), get('api/top', { by: 'domain', range: '24h', limit: 8 }), get('api/top', { by: 'ip', range: '24h', limit: 6 })])
    probes.value = p.latest
    topDomains.value = d.rows
    topIps.value = i.rows
    sideError.value = ''
  } catch (e) { sideError.value = '出口与排行更新失败，' + e.message }
}
watch([trendBy, trendRange], () => { trend.value = null; loadTrend() })
let timer = null
onMounted(() => {
  loadTrend()
  loadSide()
  timer = setInterval(() => { if (!document.hidden) { loadTrend(); loadSide() } }, 60000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>
